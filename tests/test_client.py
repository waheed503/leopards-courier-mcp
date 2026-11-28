import json
from dataclasses import replace
from urllib.parse import quote_plus
import httpx
import pytest
from leopards_mcp.client import Client, Settings, CarrierError, redact, WRITES, validate_response
from test_models import PACKET


def settings(tmp_path, **kwargs):
    return replace(Settings('demo-key', 'demo-password', booking_journal=tmp_path/'journal.db'), **kwargs)


@pytest.mark.parametrize('endpoint', sorted(WRITES))
@pytest.mark.parametrize('enabled,confirmed', [(False, False), (True, False), (False, True), (True, 'true'), (True, 1)])
async def test_write_gate(endpoint, enabled, confirmed, tmp_path):
    def forbidden(request):
        pytest.fail('blocked write reached network')
    with pytest.raises(CarrierError, match='Write blocked'):
        await Client(settings(tmp_path, allow_writes=enabled), httpx.MockTransport(forbidden)).request(endpoint, confirm=confirmed)


@pytest.mark.parametrize('endpoint', sorted(WRITES))
async def test_production_gate(endpoint, tmp_path):
    with pytest.raises(CarrierError, match='Production writes blocked'):
        await Client(settings(tmp_path, environment='production', allow_writes=True), httpx.MockTransport(lambda r: pytest.fail('network'))).request(endpoint, confirm=True)


@pytest.mark.parametrize('code', [301, 302, 307, 308, 400, 401, 403, 404, 409, 429, 500, 502, 503])
@pytest.mark.parametrize('write', [False, True])
async def test_http_error_no_retry_or_redirect(code, write, tmp_path):
    calls=[]
    def handler(request):
        calls.append(request)
        return httpx.Response(code, headers={'location': 'https://example.com/'}, text='demo-password')
    c=Client(settings(tmp_path, allow_writes=True),httpx.MockTransport(handler))
    with pytest.raises(CarrierError) as exc:
        await c.request('cancelBookedPackets' if write else 'getInvoices', {'cn_numbers':'KI123456789'} if write else {}, confirm=write)
    assert 'demo-password' not in str(exc.value) and len(calls)==1
    if write: assert 'unknown' in str(exc.value)


@pytest.mark.parametrize('failure', [httpx.ConnectTimeout,httpx.ReadTimeout,httpx.WriteTimeout,httpx.ConnectError,httpx.RemoteProtocolError])
async def test_transport_error(failure,tmp_path):
    def handler(req): raise failure(str(req.url),request=req)
    with pytest.raises(CarrierError) as exc:
        await Client(settings(tmp_path),httpx.MockTransport(handler)).request('getInvoices')
    assert 'demo-password' not in str(exc.value)
    assert exc.value.__cause__ is None


@pytest.mark.parametrize('body', [b'',b'<html>bad</html>',b'{',b'{"status":1,"error":0,"data":[NaN]}',b'['*2000+b']'*2000, b'x'*(8*1024*1024+1)])
async def test_invalid_body(body,tmp_path):
    with pytest.raises(CarrierError):
        await Client(settings(tmp_path),httpx.MockTransport(lambda r:httpx.Response(200,content=body))).request('getInvoices')


@pytest.mark.parametrize('data',[None,[],{}, {'status':0,'error':'secret'},{'status':True,'error':0},{'status':1.0,'error':0},{'status':1,'error':False},{'status':'1','error':{'x':'bad'}},{'status':1,'error':'failure'}, {'status':1,'data':[]}])
def test_bad_envelopes(data):
    with pytest.raises(CarrierError): validate_response('getInvoices',data,{})


@pytest.mark.parametrize('status',[1,'1'])
@pytest.mark.parametrize('error',[0,'0','',None,'null'])
def test_valid_envelopes(status,error):
    validate_response('getInvoices',{'status':status,'error':error,'data':[]},{})


@pytest.mark.parametrize('endpoint,field',[('getAllCities','city_list'),('trackBookedPacket','packet_list'),('getBookedPacketLastStatus','packet_list'),('getPaymentDetails','payment_list'),('getBankList','bank_list'),('getInvoices','data'),('getShippingCharges','data'),('getShipperDetails','data'),('getElectronicProofOfDelivery','data'),('downloadLoadSheet','data'),('shipperAdviceList','packet_list'),('getShipmentDetailsByOrderID','data'),('activityLog','data')])
@pytest.mark.parametrize('bad',[None,{},'bad',[None],[1]])
def test_bad_read_shape(endpoint,field,bad):
    with pytest.raises(CarrierError): validate_response(endpoint,{'status':1,'error':0,field:bad},{})


@pytest.mark.parametrize('endpoint,data',[('bookPacket',{}),('bookPacket',{'track_number':'KI123456789'}),('bookPacket',{'track_number':'','slip_link':'https://example.com'}),('generateLoadSheet',{}),('generateLoadSheet',{'load_sheet_id':False}),('createShipper',{'data':[]}),('createShipper',{'data':[{}]}),('updateShipperAdvice',{'data':[]}),('getTariffDetails',{'packet_charges':{}})])
def test_critical_result(endpoint,data):
    with pytest.raises(CarrierError): validate_response(endpoint,{'status':1,'error':0,**data},{})


@pytest.mark.parametrize('rows',[[],[{}],[{'booked_packet_order_id':'OTHER','track_number':'KI123456789','slip_link':'https://example.com'}],[{'booked_packet_order_id':'DEMO-001','track_number':'KI123456789','slip_link':'https://example.com'}]*2])
def test_batch_mismatch(rows):
    with pytest.raises(CarrierError): validate_response('batchBookPacket',{'status':1,'error':0,'data':rows},{'packets':[PACKET]})


@pytest.mark.parametrize('endpoint',['https://evil.test','../getInvoices','bookPacket/','GET'])
async def test_unknown_endpoint(endpoint,tmp_path):
    with pytest.raises(ValueError,match='Unknown'):
        await Client(settings(tmp_path),httpx.MockTransport(lambda r:pytest.fail('network'))).request(endpoint)


@pytest.mark.parametrize('param',['api_key','api_password'])
async def test_credential_override(param,tmp_path):
    with pytest.raises(ValueError,match='Credentials'):
        await Client(settings(tmp_path),httpx.MockTransport(lambda r:pytest.fail('network'))).request('getInvoices',{param:'injected'})


def test_settings_and_redaction(monkeypatch):
    for args in [('', 'secret'),('key',' '),('key','secret','invalid'),('key','secret','staging',False,'wrong')]:
        with pytest.raises(ValueError): Settings(*args)
    assert 'secret' not in repr(Settings('key','secret'))
    secret='demo password&123'
    clean=redact({'username':'a','apiPassword':'b','nested':[{secret:quote_plus(secret),'token':'abc','data':secret}], 'n':123},(secret,'123'))
    assert secret not in json.dumps(clean) and quote_plus(secret) not in json.dumps(clean) and clean['n']=='[REDACTED]'
    monkeypatch.setenv('LCS_API_KEY','key');monkeypatch.setenv('LCS_API_PASSWORD','secret')
    monkeypatch.setenv('LCS_ALLOW_WRITES','TRUE');monkeypatch.setenv('LCS_ALLOW_PRODUCTION_WRITES','1')
    assert Settings.from_env().allow_writes is False and Settings.from_env().allow_production_writes is False

async def test_batch_wrong_alias(tmp_path):
    with pytest.raises(CarrierError,match='explicitly configured'):
        await Client(settings(tmp_path,allow_writes=True,batch_endpoint='batchBookPacket'),httpx.MockTransport(lambda r:pytest.fail('network'))).request('batchBookPacketsv2',{'packets':[PACKET]},confirm=True)

@pytest.mark.parametrize('packets',[[],None,{},[PACKET]*26])
async def test_batch_size(tmp_path,packets):
    with pytest.raises(CarrierError,match='batch size'):
        await Client(settings(tmp_path,allow_writes=True,batch_endpoint='batchBookPacket'),httpx.MockTransport(lambda r:pytest.fail('network'))).request('batchBookPacket',{'packets':packets},confirm=True)
