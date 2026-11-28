from __future__ import annotations

from datetime import date
from typing import Annotated, Literal, Any
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator, field_validator

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
CN = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[A-Za-z0-9]{1,32}$")]
CNs = Annotated[list[CN], Field(min_length=1, max_length=50)]
Positive = Annotated[int, Field(strict=True, gt=0)]
Nonnegative = Annotated[int, Field(strict=True, ge=0)]
City = Positive | Literal["self"]

class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, hide_input_in_errors=True)

class Packet(StrictModel):
    booked_packet_weight: Positive = Field(description="Actual weight in grams")
    booked_packet_no_piece: Positive
    booked_packet_collect_amount: Nonnegative = Field(description="COD amount in PKR; zero for prepaid")
    booked_packet_order_id: Text = Field(description="Merchant order ID; required locally for reconciliation")
    origin_city: City
    destination_city: City
    shipment_id: Positive
    shipment_name_eng: Text = "self"
    shipment_email: Text = "self"
    shipment_phone: Text = "self"
    shipment_address: Text = "self"
    consignment_name_eng: Text
    consignment_phone: Text
    consignment_address: Text
    special_instructions: Text
    consignment_email: str | None = None
    consignment_phone_two: str | None = None
    consignment_phone_three: str | None = None
    booked_packet_vol_weight_w: Positive | None = None
    booked_packet_vol_weight_h: Positive | None = None
    booked_packet_vol_weight_l: Positive | None = None
    shipment_type: Text | None = None
    custom_data: list[dict[str, Any]] | None = None
    return_address: Text | None = None
    return_city: Positive | None = None
    is_vpc: Literal[0, 1] | None = None

    @field_validator("is_vpc", mode="before")
    @classmethod
    def strict_vpc(cls, value):
        if value is not None and type(value) is not int:
            raise ValueError("is_vpc must be integer 0 or 1")
        return value

    @model_validator(mode="after")
    def vpc_order(self):
        if self.is_vpc == 1:
            import re
            if not re.fullmatch(r"[A-Za-z]{2}[0-9]{8,9}", self.booked_packet_order_id):
                raise ValueError("VPC order ID must be a consignment number")
        return self

class Shipper(StrictModel):
    shipment_name: Text
    shipment_email: str | None = None
    shipment_phone: Text
    shipment_address: Text
    bank_id: Positive
    city_id: Positive
    bank_account_no: str | None = None
    bank_account_title: str | None = None
    bank_branch: str | None = None
    bank_account_iban_no: str | None = None
    cnic: str | None = None
    return_address: str | None = None

class Advice(StrictModel):
    id: Positive
    cn_number: CN
    shipper_advice_status: Literal["RA", "RT"]
    shipper_remarks: Text


def date_range(start: date, end: date) -> dict[str, str]:
    if start > end or (end - start).days > 30:
        raise ValueError("Date range must be ordered and span at most 30 days (local safety limit)")
    return {"from_date": start.isoformat(), "to_date": end.isoformat()}
