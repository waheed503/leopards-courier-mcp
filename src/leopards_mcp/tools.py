"""Typed tool handlers, independent of the MCP transport for unit testing."""
from __future__ import annotations
from datetime import date
from typing import Annotated
from pydantic import Field, StrictBool
from .client import Client, Settings
from .models import Packet, Shipper, Advice, CNs, Positive, Nonnegative, Text, date_range

def client() -> Client:
    return Client(Settings.from_env())


def csv(values: list[str]) -> str:
    return ",".join(dict.fromkeys(values))


async def list_cities():
    """List carrier city IDs, available shipment types and origin/destination permissions."""
    return await client().request("getAllCities")


async def track_shipments(cn_numbers: CNs):
    """Track up to 50 merchant consignments, including activity history and current status."""
    return await client().request("trackBookedPacket", {"track_numbers": csv(cn_numbers)})


async def shipment_statuses(from_date: date, to_date: date):
    """Retrieve last shipment statuses for an inclusive date range (max 31 calendar days locally)."""
    return await client().request("getBookedPacketLastStatus", date_range(from_date, to_date))


async def shipments_by_order_id(order_ids: Annotated[list[Text], Field(min_length=1, max_length=50)]):
    """Find existing consignments by merchant order IDs; use before booking or after uncertain writes."""
    return await client().request("getShipmentDetailsByOrderID", {"shipment_order_id": order_ids})


async def payment_details(cn_numbers: CNs):
    """Get payment status and invoice/cheque references for up to 50 consignments; not proof of bank receipt."""
    return await client().request("getPaymentDetails", {"cn_numbers": csv(cn_numbers)})


async def shipping_charges(cn_numbers: CNs):
    """Retrieve billed shipment, COD, return and tax charges for up to 50 consignments."""
    return await client().request("getShippingCharges", {"cn_numbers": csv(cn_numbers)})


async def tariff_quote(packet_weight: Positive, shipment_type: Positive, origin_city: Positive,
                       destination_city: Positive, cod_amount: Nonnegative):
    """Get merchant tariff using weight, shipment type ID, city IDs and COD amount (zero if prepaid). Verify tariff weight unit with carrier."""
    return await client().request("getTariffDetails", {"packet_weight": packet_weight,
        "shipment_type": shipment_type, "origin_city": origin_city,
        "destination_city": destination_city, "cod_amount": cod_amount})


async def list_invoices():
    """List merchant invoice/cheque records and payment status; reconcile against actual bank receipts."""
    return await client().request("getInvoices")


async def list_banks():
    """Get supported bank IDs from the carrier (uses documented POST example)."""
    return await client().request("getBankList")


async def shipper_details(request_param: Text, request_value: Text):
    """Retrieve shipper details using a carrier-approved lookup parameter and value; may include financial/identity data. Verify supported parameters with carrier."""
    return await client().request("getShipperDetails", {"request_param": request_param, "request_value": request_value})


async def proof_of_delivery(cn_numbers: CNs):
    """Retrieve electronic proof of delivery metadata; may contain signatures and location. Do not automatically download links."""
    return await client().request("getElectronicProofOfDelivery", {"cn_number": csv(cn_numbers)})


async def load_sheet_details(load_sheet_id: Positive):
    """Retrieve JSON shipment details for an existing load sheet; not a new load sheet."""
    return await client().request("downloadLoadSheet", {"load_sheet_id": load_sheet_id, "response_type": "JSON"})


async def shipper_advice_by_date(from_date: date, to_date: date,
                                 origin_city: Positive | None = None, destination_city: Positive | None = None):
    """List consignments needing shipper advice using the documented date-range request variant."""
    payload = date_range(from_date, to_date)
    payload.update({k: v for k, v in {"origin_city": origin_city, "destination_city": destination_city}.items() if v is not None})
    return await client().request("shipperAdviceList", payload)


async def shipper_advice_list(product: str = "", status: str = "", origin_id: str = "",
                              destination_id: str = "", from_date: date | None = None,
                              to_date: date | None = None, cn_number: str = "", start: Nonnegative = 0,
                              length: Annotated[int, Field(strict=True, ge=1, le=100)] = 50):
    """List shipper advice using the newer paginated variant. Use a narrow date or CN filter."""
    if (from_date is None) != (to_date is None):
        raise ValueError("Supply both dates or neither")
    if from_date is not None and to_date is not None:
        date_range(from_date, to_date)
    return await client().request("shipperAdviceList", {"product": product, "status": status,
        "origionID": origin_id, "destinationID": destination_id, "dateFrom": from_date.isoformat() if from_date else "",
        "toDate": to_date.isoformat() if to_date else "", "Cn_number": cn_number, "start": start, "length": length})


async def activity_log(product: str = "", status: str = "", cn_number: str = "",
                       start: Nonnegative = 0, length: Annotated[int, Field(strict=True, ge=1, le=100)] = 50):
    """Read paginated merchant activity log; filter by product, status or consignment."""
    return await client().request("activityLog", {"product": product, "status": status,
        "Cn_number": cn_number, "start": start, "length": length})


async def book_shipment(packet: Packet, confirm: StrictBool = False):
    """Book a shipment. Check the order ID for duplicates first and obtain explicit user confirmation before setting confirm=true."""
    return await client().request("bookPacket", packet.model_dump(exclude_none=True), confirm=confirm)


async def batch_book_shipments(packets: Annotated[list[Packet], Field(min_length=1, max_length=25)], confirm: StrictBool = False):
    """Book multiple shipments (local cap 25). Requires verified LCS_BATCH_ENDPOINT and explicit user confirmation. Never replay an uncertain batch."""
    c = client()
    if not c.settings.batch_endpoint:
        raise ValueError("Set LCS_BATCH_ENDPOINT after confirming exact endpoint with Leopards")
    ids = [p.booked_packet_order_id.casefold() for p in packets]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate order IDs in batch")
    return await c.request(c.settings.batch_endpoint, {"packets": [p.model_dump(exclude_none=True) for p in packets]}, confirm=confirm)


async def cancel_shipments(cn_numbers: CNs, confirm: StrictBool = False):
    """Cancel booked consignments. Confirm exact CNs with user before setting confirm=true; eligibility decided by carrier."""
    return await client().request("cancelBookedPackets", {"cn_numbers": csv(cn_numbers)}, confirm=confirm)


async def generate_load_sheet(cn_numbers: CNs, courier_name: Text, courier_code: Text, confirm: StrictBool = False):
    """Generate a new load sheet for selected CNs and courier; confirm before creation."""
    return await client().request("generateLoadSheet", {"cn_numbers": list(dict.fromkeys(cn_numbers)),
        "courier_name": courier_name, "courier_code": courier_code}, confirm=confirm)


async def create_shipper(shipper: Shipper, confirm: StrictBool = False):
    """Create a shipper account, potentially including sensitive bank details. Explicitly confirm all details first. Returned login secrets are stripped; use portal for credentials."""
    return await client().request("createShipper", shipper.model_dump(exclude_none=True), confirm=confirm)


async def update_shipper_advice(advices: Annotated[list[Advice], Field(min_length=1, max_length=25)], confirm: StrictBool = False):
    """Submit shipper advice codes RA or RT. Verify the meaning and consequence with carrier and confirm each record with user before setting confirm=true."""
    if len({a.id for a in advices}) != len(advices) or len({a.cn_number.upper() for a in advices}) != len(advices):
        raise ValueError("Duplicate advice IDs or CNs")
    return await client().request("updateShipperAdvice", {"data": [a.model_dump() for a in advices]}, confirm=confirm)



TOOL_SPECS = [
    (list_cities, True),
    (track_shipments, True),
    (shipment_statuses, True),
    (shipments_by_order_id, True),
    (payment_details, True),
    (shipping_charges, True),
    (tariff_quote, True),
    (list_invoices, True),
    (list_banks, True),
    (shipper_details, True),
    (proof_of_delivery, True),
    (load_sheet_details, True),
    (shipper_advice_by_date, True),
    (shipper_advice_list, True),
    (activity_log, True),
    (book_shipment, False),
    (batch_book_shipments, False),
    (cancel_shipments, False),
    (generate_load_sheet, False),
    (create_shipper, False),
    (update_shipper_advice, False),
]
