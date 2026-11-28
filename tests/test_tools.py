"""Independent wire contract fixtures transcribed from merchant API v2.0."""
import json
from datetime import date
import httpx
import pytest
from leopards_mcp import tools
from leopards_mcp.client import Client, Settings, CarrierError
from leopards_mcp.models import Packet, Shipper, Advice
from test_models import PACKET

CN='KI123456789'; CN2='KI123456780'; D1=date(2026,1,1); D2=date(2026,1,2)
DATES={'from_date':'2026-01-01','to_date':'2026-01-02'}
SHIP={'shipment_name':'Example','shipment_phone':'03000000000','shipment_address':'Example address','bank_id':1,'city_id':2}
ADV={'id':1,'cn_number':CN,'shipper_advice_status':'RA','shipper_remarks':'Example'}
PACK={**PACKET,'shipment_name_eng':'self','shipment_email':'self','shipment_phone':'self','shipment_address':'self'}
SLIP={'track_number':CN,'slip_link':'https://example.invalid/slip'}
CASES=[
('list_cities',{},'POST','getAllCities',{}, {'city_list':[]}),
('track_shipments',{'cn_numbers':[CN,CN2,CN]},'POST','trackBookedPacket',{'track_numbers':f'{CN},{CN2}'},{'packet_list':[]}),
('shipment_statuses',{'from_date':D1,'to_date':D2},'GET','getBookedPacketLastStatus',DATES,{'packet_list':[]}),
('shipments_by_order_id',{'order_ids':['DEMO-001']},'POST','getShipmentDetailsByOrderID',{'shipment_order_id':['DEMO-001']},{'data':[]}),
('payment_details',{'cn_numbers':[CN,CN2]},'GET','getPaymentDetails',{'cn_numbers':f'{CN},{CN2}'},{'payment_list':[]}),
('shipping_charges',{'cn_numbers':[CN]},'GET','getShippingCharges',{'cn_numbers':CN},{'data':[]}),
('tariff_quote',{'packet_weight':500,'shipment_type':1,'origin_city':2,'destination_city':3,'cod_amount':0},'GET','getTariffDetails',{'packet_weight':500,'shipment_type':1,'origin_city':2,'destination_city':3,'cod_amount':0},{'packet_charges':{'shipment_charges':'100'}}),
('list_invoices',{},'GET','getInvoices',{}, {'data':[]}),
('list_banks',{},'POST','getBankList',{}, {'bank_list':[]}),
('shipper_details',{'request_param':'shipment_id','request_value':'1'},'GET','getShipperDetails',{'request_param':'shipment_id','request_value':'1'},{'data':[]}),
('proof_of_delivery',{'cn_numbers':[CN]},'GET','getElectronicProofOfDelivery',{'cn_number':CN},{'data':[]}),
('load_sheet_details',{'load_sheet_id':123},'POST','downloadLoadSheet',{'load_sheet_id':123,'response_type':'JSON'},{'data':[]}),
('shipper_advice_by_date',{'from_date':D1,'to_date':D2,'origin_city':2,'destination_city':3},'POST','shipperAdviceList',{**DATES,'origin_city':2,'destination_city':3},{'packet_list':[]}),
('shipper_advice_list',{'product':'X','status':'RA','origin_id':'2','destination_id':'3','from_date':D1,'to_date':D2,'cn_number':CN,'start':10,'length':20},'POST','shipperAdviceList',{'product':'X','status':'RA','origionID':'2','destinationID':'3','dateFrom':'2026-01-01','toDate':'2026-01-02','Cn_number':CN,'start':10,'length':20},{'data':[],'totalrecords':0}),
('activity_log',{'product':'X','status':'RA','cn_number':CN,'start':10,'length':20},'POST','activityLog',{'product':'X','status':'RA','Cn_number':CN,'start':10,'length':20},{'data':[],'totalrecords':0}),
('book_shipment',{'packet':Packet(**PACKET),'confirm':True},'POST','bookPacket',PACK,SLIP),
('batch_book_shipments',{'packets':[Packet(**PACKET)],'confirm':True},'POST','batchBookPacketv2',{'packets':[PACK]},{'data':[{**SLIP,'booked_packet_order_id':'DEMO-001'}]}),
('cancel_shipments',{'cn_numbers':[CN,CN],'confirm':True},'POST','cancelBookedPackets',{'cn_numbers':CN},{}),
('generate_load_sheet',{'cn_numbers':[CN,CN,CN2],'courier_name':'Example','courier_code':'1','confirm':True},'POST','generateLoadSheet',{'cn_numbers':[CN,CN2],'courier_name':'Example','courier_code':'1'},{'load_sheet_id':'123'}),
('create_shipper',{'shipper':Shipper(**SHIP),'confirm':True},'POST','createShipper',SHIP,{'data':[{'shipment_id':1}]}),
('update_shipper_advice',{'advices':[Advice(**ADV)],'confirm':True},'POST','updateShipperAdvice',{'data':[ADV]},{'data':'Shipper Advice Updated successfully'}),
]

@pytest.mark.parametrize('name,kwargs,method,endpoint,payload,response',CASES,ids=[c[0] for c in CASES])
@pytest.mark.parametrize('environment,host',[('staging','merchantapistaging.leopardscourier.com'),('production','merchantapi.leopardscourier.com')])
async def test_wire_contract(name,kwargs,method,endpoint,payload,response,environment,host,monkeypatch,tmp_path):
    calls=[]
    def handler(req):
        calls.append(req)
        assert req.method==method and req.url.host==host and req.url.scheme=='https'
        assert req.url.path==f'/api/{endpoint}/format/json/'
        expected={**payload,'api_key':'demo-key','api_password':'demo-password'}
        if method=='GET': assert dict(req.url.params)=={k:str(v) for k,v in expected.items()}
        else:
            assert not req.url.query and json.loads(req.content)==expected
            assert req.headers['content-type']=='application/json'
        return httpx.Response(200,json={'status':1,'error':0,**response})
    c=Client(Settings('demo-key','demo-password',environment,True,'batchBookPacketv2',True,tmp_path/'journal.db'),httpx.MockTransport(handler))
    monkeypatch.setattr(tools,'client',lambda:c)
    assert await getattr(tools,name)(**kwargs)=={'status':1,'error':0,**response}
    assert len(calls)==1


def test_all_handlers_have_contracts():
    assert {f.__name__ for f,_ in tools.TOOL_SPECS}=={c[0] for c in CASES}
    assert len(tools.TOOL_SPECS)==21

@pytest.mark.parametrize('endpoint',['batchBookPacket','batchBookPacketsv2','batchBookPacketv2'])
async def test_batch_alias(endpoint,tmp_path,monkeypatch):
    def handler(req):
        assert req.url.path==f'/api/{endpoint}/format/json/'
        return httpx.Response(200,json={'status':1,'error':0,'data':[{**SLIP,'booked_packet_order_id':'DEMO-001'}]})
    monkeypatch.setattr(tools,'client',lambda:Client(Settings('key','password',allow_writes=True,batch_endpoint=endpoint,booking_journal=tmp_path/'j.db'),httpx.MockTransport(handler)))
    await tools.batch_book_shipments([Packet(**PACKET)],True)

async def test_batch_duplicates_and_unset(monkeypatch):
    monkeypatch.setattr(tools,'client',lambda:Client(Settings('key','password')))
    with pytest.raises(ValueError,match='Set LCS_BATCH_ENDPOINT'): await tools.batch_book_shipments([Packet(**PACKET)])
    monkeypatch.setattr(tools,'client',lambda:Client(Settings('key','password',batch_endpoint='batchBookPacket')))
    with pytest.raises(ValueError,match='Duplicate'): await tools.batch_book_shipments([Packet(**PACKET)]*2)

@pytest.mark.parametrize('start,end',[(D1,None),(None,D2),(D2,D1),(date(2026,1,1),date(2026,3,1))])
async def test_invalid_dates(start,end):
    with pytest.raises(ValueError): await tools.shipper_advice_list(from_date=start,to_date=end)

async def test_duplicate_advice():
    with pytest.raises(ValueError,match='Duplicate'): await tools.update_shipper_advice([Advice(**ADV)]*2,True)

async def test_default_filters(monkeypatch):
    calls=[]
    class Recorder:
        async def request(self,endpoint,payload): calls.append((endpoint,payload)); return {}
    monkeypatch.setattr(tools,'client',lambda:Recorder())
    await tools.shipper_advice_list()
    await tools.shipper_advice_by_date(D1,D2)
    assert calls[0][1]=={'product':'','status':'','origionID':'','destinationID':'','dateFrom':'','toDate':'','Cn_number':'','start':0,'length':50}
    assert calls[1][1]==DATES
