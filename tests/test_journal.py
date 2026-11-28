import asyncio
import sqlite3
from contextlib import closing
from concurrent.futures import ThreadPoolExecutor
import httpx
import pytest
from leopards_mcp.client import Client, Settings, CarrierError
from leopards_mcp.journal import reserve, ReservationError
from test_models import PACKET


def test_reservation_atomic(tmp_path):
    path=tmp_path/'j.db'
    reserve(path,'staging','key',['order-a'])
    with pytest.raises(ReservationError): reserve(path,'staging','key',['order-b','ORDER-A'])
    reserve(path,'staging','key',['order-b'])
    reserve(path,'production','key',['order-a'])
    reserve(path,'staging','other',['order-a'])
    with closing(sqlite3.connect(path)) as conn: assert conn.execute('select count(*) from reservations').fetchone()[0]==4
    assert b'order-a' not in path.read_bytes()
    assert path.stat().st_mode & 0o777 == 0o600

@pytest.mark.parametrize('ids',[[],['same','SAME'],['same',' same ']])
def test_reservation_duplicate(tmp_path,ids):
    with pytest.raises(ReservationError): reserve(tmp_path/'j.db','staging','key',ids)


def test_concurrent_reservation(tmp_path):
    def work(_):
        try: reserve(tmp_path/'j.db','staging','key',['order']); return True
        except ReservationError: return False
    with ThreadPoolExecutor(max_workers=8) as pool: results=list(pool.map(work,range(16)))
    assert sum(results)==1

@pytest.mark.parametrize('outcome',['success','timeout','partial','bad-json','redirect'])
async def test_repeat_blocked_after_any_outcome(tmp_path,outcome):
    calls=[]
    def handler(req):
        calls.append(req)
        if outcome=='timeout': raise httpx.ReadTimeout('timeout',request=req)
        if outcome=='partial': return httpx.Response(200,json={'status':0,'error':'failure'})
        if outcome=='bad-json': return httpx.Response(200,text='bad')
        if outcome=='redirect': return httpx.Response(302,headers={'location':'https://example.com'})
        return httpx.Response(200,json={'status':1,'error':0,'track_number':'KI123456789','slip_link':'https://example.com'})
    settings=Settings('key','password',allow_writes=True,batch_endpoint='batchBookPacket',booking_journal=tmp_path/'j.db')
    c=Client(settings,httpx.MockTransport(handler))
    if outcome=='success': await c.request('bookPacket',PACKET,confirm=True)
    else:
        with pytest.raises(CarrierError): await c.request('bookPacket',PACKET,confirm=True)
    # New Client / process state, then cross-operation batch attempt.
    with pytest.raises(CarrierError,match='already reserved'):
        await Client(settings,httpx.MockTransport(handler)).request('batchBookPacket',{'packets':[PACKET]},confirm=True)
    assert len(calls)==1

@pytest.mark.parametrize('path_type',['unset','missing_parent','directory','corrupt'])
async def test_journal_unavailable(tmp_path,path_type):
    path={'unset':None,'missing_parent':tmp_path/'missing'/'j.db','directory':tmp_path,'corrupt':tmp_path/'bad.db'}[path_type]
    if path_type=='corrupt': path.write_text('not sqlite')
    c=Client(Settings('key','password',allow_writes=True,booking_journal=path),httpx.MockTransport(lambda r:pytest.fail('must fail closed')))
    with pytest.raises(CarrierError): await c.request('bookPacket',PACKET,confirm=True)

async def test_concurrent_booking(tmp_path):
    calls=[]
    async def handler(req):
        calls.append(req); await asyncio.sleep(.01)
        return httpx.Response(200,json={'status':1,'error':0,'track_number':'KI123456789','slip_link':'https://example.com'})
    c=Client(Settings('key','password',allow_writes=True,booking_journal=tmp_path/'j.db'),httpx.MockTransport(handler))
    results=await asyncio.gather(*[c.request('bookPacket',PACKET,confirm=True) for _ in range(5)],return_exceptions=True)
    assert len(calls)==1 and sum(isinstance(r,CarrierError) for r in results)==4
