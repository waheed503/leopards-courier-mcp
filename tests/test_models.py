from datetime import date
import pytest
from pydantic import ValidationError
from leopards_mcp.models import Packet, Advice, date_range

PACKET = dict(booked_packet_weight=500, booked_packet_no_piece=1, booked_packet_collect_amount=0,
    booked_packet_order_id="DEMO-001", origin_city="self", destination_city=789, shipment_id=1,
    consignment_name_eng="Example", consignment_phone="03000000000", consignment_address="Example address", special_instructions="Handle with care")

@pytest.mark.parametrize("field,value", [("booked_packet_weight", 0), ("booked_packet_collect_amount", -1), ("consignment_phone", 3000000000), ("destination_city", "Lahore"), ("api_key", "secret")])
def test_validation(field, value):
    with pytest.raises(ValidationError):
        Packet.model_validate({**PACKET, field: value})


def test_packet():
    p = Packet.model_validate(PACKET)
    assert p.consignment_phone == "03000000000"
    assert p.shipment_name_eng == "self"
    assert "consignment_email" not in p.model_dump(exclude_none=True)
    with pytest.raises(ValidationError):
        Packet.model_validate({**PACKET, "is_vpc": 1})


def test_dates_and_advice():
    assert date_range(date(2026, 1, 1), date(2026, 1, 2))["to_date"] == "2026-01-02"
    with pytest.raises(ValueError):
        date_range(date(2026, 2, 1), date(2026, 1, 1))
    with pytest.raises(ValueError):
        date_range(date(2026, 1, 1), date(2026, 3, 1))
    with pytest.raises(ValidationError):
        Advice(id=1, cn_number="KI123456789", shipper_advice_status="INVALID", shipper_remarks="Example")

@pytest.mark.parametrize('field,value',[(f,v) for f in ['booked_packet_weight','booked_packet_no_piece','shipment_id','destination_city'] for v in [-1,0,True,1.5,'1',None]]+[(f,v) for f in ['consignment_name_eng','consignment_phone','consignment_address','special_instructions','booked_packet_order_id'] for v in ['', '   ',None,'x'*501]])
def test_packet_boundaries(field,value):
    with pytest.raises(ValidationError): Packet(**{**PACKET,field:value})

@pytest.mark.parametrize('order',['KI12345678','KI123456789'])
def test_valid_vpc(order):
    assert Packet(**{**PACKET,'booked_packet_order_id':order,'is_vpc':1}).is_vpc==1

@pytest.mark.parametrize('order',['DEMO001','1234567890','KI123','KI1234567890'])
def test_invalid_vpc(order):
    with pytest.raises(ValidationError): Packet(**{**PACKET,'booked_packet_order_id':order,'is_vpc':1})

@pytest.mark.parametrize('field',list(PACKET))
def test_required_packet_fields(field):
    with pytest.raises(ValidationError): Packet(**{k:v for k,v in PACKET.items() if k!=field})

@pytest.mark.parametrize('value',[[],['KI123456789']*51,[''],['KI,INJECT'],['../../x'],[123]])
def test_cn_list_validation(value):
    from pydantic import TypeAdapter
    from leopards_mcp.models import CNs
    with pytest.raises(ValidationError): TypeAdapter(CNs).validate_python(value)

@pytest.mark.parametrize('field,value',[('id',0),('id',True),('cn_number','a,b'),('shipper_advice_status','ra'),('shipper_remarks','')])
def test_advice_invalid(field,value):
    with pytest.raises(ValidationError): Advice(**{**dict(id=1,cn_number='KI123456789',shipper_advice_status='RA',shipper_remarks='Example'),field:value})

@pytest.mark.parametrize('span',[0,1,30])
def test_date_boundary(span):
    from datetime import timedelta
    d=date(2026,1,1)
    assert date_range(d,d+timedelta(days=span))['from_date']=='2026-01-01'

@pytest.mark.parametrize('value',[True,False,'1',1.0,2,-1])
def test_vpc_strict(value):
    with pytest.raises(ValidationError): Packet(**{**PACKET,'is_vpc':value})
