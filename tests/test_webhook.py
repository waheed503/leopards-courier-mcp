import sqlite3
from contextlib import closing
from starlette.testclient import TestClient
from leopards_mcp.webhook import create_app


def test_webhook(tmp_path):
    secret = "x" * 32
    db = tmp_path / "events.sqlite3"
    client = TestClient(create_app(secret, db))
    payload = {"data": [{"cn_number": "KI123456789", "status": "DV", "receiver_name": "Example person", "reason": "", "activity_date": "2026-01-01 12:30:00"}]}
    assert client.post("/webhooks/leopards", json=payload).status_code == 401
    headers = {"X-LCS-Webhook-Secret": secret}
    assert client.post("/webhooks/leopards", json={"data": []}, headers=headers).status_code == 400
    for _ in range(2):
        response = client.post("/webhooks/leopards", json=payload, headers=headers)
        assert response.status_code == 202
        assert response.json() == [{"status": 1, "errors": []}]
    with closing(sqlite3.connect(db)) as conn:
        assert conn.execute("select cn, status from events").fetchall() == [("KI123456789", "DV")]
    assert b"Example person" not in db.read_bytes()

import pytest
from leopards_mcp.webhook import STATUS_NAMES,TERMINAL
SECRET='a'*32
HEADERS={'X-LCS-Webhook-Secret':SECRET}
EVENT={'cn_number':'KI123456789','status':'DV','receiver_name':'Synthetic','reason':'','activity_date':'2026-01-01 12:30:00'}

@pytest.mark.parametrize('status',list(STATUS_NAMES)+['FUTURE_CODE'])
def test_status_codes(tmp_path,status):
    db=tmp_path/'events.db'; c=TestClient(create_app(SECRET,db))
    assert c.post('/webhooks/leopards',json={'data':[{**EVENT,'status':status}]},headers=HEADERS).status_code==202
    with closing(sqlite3.connect(db)) as conn: assert conn.execute('select status from events').fetchone()==(status,)
    assert TERMINAL=={'DV','RW','DW','RS','DR'}

@pytest.mark.parametrize('changes',[{'activity_date':'2026-02-30 12:30:00'},{'activity_date':'2026-1-1 1:1:1'},{'activity_date':'2026-01-01T12:30:00'},{'activity_date':'2026-01-01 24:30:00'},{'cn_number':'a,b'},{'cn_number':''},{'status':''},{'receiver_name':123},{'reason':'x'*1001}])
def test_invalid_batch_atomic(tmp_path,changes):
    db=tmp_path/'events.db';c=TestClient(create_app(SECRET,db))
    assert c.post('/webhooks/leopards',json={'data':[EVENT,{**EVENT,**changes}]},headers=HEADERS).status_code==400
    if db.exists():
        with closing(sqlite3.connect(db)) as conn: assert conn.execute('select count(*) from events').fetchone()[0]==0

@pytest.mark.parametrize('body',[b'not json',b'{}',b'[]',b'{"data":null}',b'x'*(1024*1024+1)])
def test_invalid_body(tmp_path,body):
    c=TestClient(create_app(SECRET,tmp_path/'db'))
    assert c.post('/webhooks/leopards',content=body,headers=HEADERS).status_code==400

@pytest.mark.parametrize('header_values',[[],[('X-LCS-Webhook-Secret','wrong')],[('X-LCS-Webhook-Secret',SECRET),('X-LCS-Webhook-Secret',SECRET)]])
def test_auth(tmp_path,header_values):
    db=tmp_path/'db';c=TestClient(create_app(SECRET,db))
    assert c.post('/webhooks/leopards',json={'data':[EVENT]},headers=header_values).status_code==401
    assert not db.exists()

def test_storage_failure(tmp_path):
    c=TestClient(create_app(SECRET,tmp_path/'missing'/'db'))
    assert c.post('/webhooks/leopards',json={'data':[EVENT]},headers=HEADERS).status_code==503

@pytest.mark.parametrize('secret',['','a'*31,'a'*32+'\n','é'*32])
def test_bad_secret(tmp_path,secret):
    with pytest.raises(ValueError): create_app(secret,tmp_path/'db')

def test_batch_limit(tmp_path):
    c=TestClient(create_app(SECRET,tmp_path/'db'))
    assert c.post('/webhooks/leopards',json={'data':[EVENT]*501},headers=HEADERS).status_code==400
    assert c.post('/webhooks/leopards',json={'data':[EVENT]*500},headers=HEADERS).status_code==202
