"""Transport layer. Only documented carrier hosts and endpoint names are allowed."""
from __future__ import annotations

import os
import asyncio
import logging
import json
from pathlib import Path
from .journal import reserve, ReservationError
from urllib.parse import quote, quote_plus
from dataclasses import dataclass, field
from typing import Any

import httpx


# The vendor requires credentials in GET query strings. Never log HTTP request URLs.
for _logger in ("httpx", "httpcore"):
    logging.getLogger(_logger).setLevel(logging.CRITICAL + 1)

BASES = {
    "staging": "https://merchantapistaging.leopardscourier.com/api/",
    "production": "https://merchantapi.leopardscourier.com/api/",
}
GET = {"getBookedPacketLastStatus", "getPaymentDetails", "getTariffDetails",
       "getShippingCharges", "getInvoices", "getShipperDetails", "getElectronicProofOfDelivery"}
POST = {"getAllCities", "trackBookedPacket", "getBankList", "bookPacket",
        "batchBookPacketsv2", "batchBookPacketv2", "batchBookPacket", "cancelBookedPackets",
        "generateLoadSheet", "downloadLoadSheet", "shipperAdviceList",
        "getShipmentDetailsByOrderID", "createShipper", "activityLog", "updateShipperAdvice"}
WRITES = {"bookPacket", "batchBookPacketsv2", "batchBookPacketv2", "batchBookPacket",
          "cancelBookedPackets", "generateLoadSheet", "createShipper", "updateShipperAdvice"}


class CarrierError(RuntimeError):
    """Safe error without request URLs, credentials or personal data."""


@dataclass(frozen=True)
class Settings:
    key: str = field(repr=False)
    password: str = field(repr=False)
    environment: str = "staging"
    allow_writes: bool = False
    batch_endpoint: str = ""
    allow_production_writes: bool = False
    booking_journal: Path | None = None

    def __post_init__(self):
        if not self.key.strip() or not self.password.strip():
            raise ValueError("Merchant credentials must be nonempty")
        if self.environment not in BASES:
            raise ValueError("LCS_ENV must be staging or production")
        if self.batch_endpoint and self.batch_endpoint not in {
            "batchBookPacketsv2", "batchBookPacketv2", "batchBookPacket"
        }:
            raise ValueError("Unsupported LCS_BATCH_ENDPOINT")

    @classmethod
    def from_env(cls):
        return cls(os.getenv("LCS_API_KEY", ""), os.getenv("LCS_API_PASSWORD", ""),
                   os.getenv("LCS_ENV", "staging"), os.getenv("LCS_ALLOW_WRITES") == "true",
                   os.getenv("LCS_BATCH_ENDPOINT", ""),
                   os.getenv("LCS_ALLOW_PRODUCTION_WRITES") == "true",
                   Path(os.environ["LCS_BOOKING_JOURNAL"]) if os.getenv("LCS_BOOKING_JOURNAL") else None)


def redact(value: Any, secrets: tuple[str, ...]) -> Any:
    """Strip credentials echoed by upstream; retain operational data for authorized users."""
    if isinstance(value, dict):
        return {redact(k, secrets): redact(v, secrets) for k, v in value.items()
                if k.lower().replace("_", "").replace("-", "") not in {"apikey", "apipassword", "userpassword", "password", "username", "accesstoken", "token", "secret", "authorization"}}
    if isinstance(value, list):
        return [redact(v, secrets) for v in value]
    if isinstance(value, str):
        for secret in secrets:
            if secret:
                for variant in {secret, quote(secret, safe=""), quote_plus(secret)}:
                    value = value.replace(variant, "[REDACTED]")
    if isinstance(value, (int, float)) and not isinstance(value, bool) and str(value) in secrets:
        return "[REDACTED]"
    return value


BATCH_ENDPOINTS = {"batchBookPacketsv2", "batchBookPacketv2", "batchBookPacket"}
LIST_FIELDS = {"getAllCities": "city_list", "trackBookedPacket": "packet_list",
    "getBookedPacketLastStatus": "packet_list", "shipperAdviceList": "packet_list",
    "getBankList": "bank_list", "getPaymentDetails": "payment_list", "getInvoices": "data",
    "getShippingCharges": "data", "getShipperDetails": "data", "getElectronicProofOfDelivery": "data",
    "downloadLoadSheet": "data", "getShipmentDetailsByOrderID": "data", "activityLog": "data",
    "createShipper": "data"}


def validate_response(endpoint: str, data: Any, params: dict[str, Any]) -> None:
    """Validate documented envelope and critical result fields, preserving vendor keys."""
    write = endpoint in WRITES
    suffix = " Check portal for partial changes before repeating." if write else " Check inputs and merchant permissions."
    if (not isinstance(data, dict) or type(data.get("status")) not in (int, str)
            or data["status"] not in (1, "1") or "error" not in data
            or not (data["error"] is None or type(data["error"]) in (int, str) and data["error"] in (0, "0", "", "null"))):
        raise CarrierError("Carrier did not report success." + suffix)
    field = LIST_FIELDS.get(endpoint)
    if endpoint == "shipperAdviceList" and "start" in params:
        field = "data"
    def nonempty(value):
        return (isinstance(value, str) and bool(value.strip())) or (type(value) is int and value > 0)
    valid = True
    if field:
        rows = data.get(field)
        valid = isinstance(rows, list) and all(isinstance(row, dict) for row in rows)
        if endpoint == "createShipper":
            valid = valid and bool(rows) and all(nonempty(row.get("shipment_id")) for row in rows)
    elif endpoint == "getTariffDetails":
        valid = isinstance(data.get("packet_charges"), dict) and bool(data["packet_charges"])
    elif endpoint == "bookPacket":
        valid = nonempty(data.get("track_number")) and nonempty(data.get("slip_link"))
    elif endpoint in BATCH_ENDPOINTS:
        rows = data.get("data")
        expected = [p["booked_packet_order_id"] for p in params["packets"]]
        valid = (isinstance(rows, list) and len(rows) == len(expected)
                 and all(isinstance(r, dict) and isinstance(r.get("booked_packet_order_id"), str)
                         and nonempty(r.get("track_number")) and nonempty(r.get("slip_link")) for r in rows)
                 and sorted(r["booked_packet_order_id"] for r in rows) == sorted(expected)
                 and len({str(r["track_number"]) for r in rows}) == len(rows))
    elif endpoint == "generateLoadSheet":
        valid = nonempty(data.get("load_sheet_id"))
    elif endpoint == "updateShipperAdvice":
        valid = isinstance(data.get("data"), str) and bool(data["data"].strip())
    if not valid:
        raise CarrierError("Unexpected carrier success response." + suffix)


class Client:
    def __init__(self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None):
        self.settings = settings
        self.transport = transport

    async def request(self, endpoint: str, params: dict[str, Any] | None = None,
                      *, confirm: bool = False) -> dict[str, Any]:
        if endpoint not in GET | POST:
            raise ValueError("Unknown carrier endpoint")
        write = endpoint in WRITES
        if write and not (self.settings.allow_writes is True and confirm is True):
            raise CarrierError("Write blocked: enable LCS_ALLOW_WRITES=true and explicitly confirm the action")
        if write and self.settings.environment == "production" and self.settings.allow_production_writes is not True:
            raise CarrierError("Production writes blocked: separate explicit opt-in required")
        params = dict(params or {})
        if {"api_key", "api_password"} & params.keys():
            raise ValueError("Credentials must come from server configuration")
        if endpoint in BATCH_ENDPOINTS and endpoint != self.settings.batch_endpoint:
            raise CarrierError("Batch endpoint must be explicitly configured and verified")
        if endpoint == "bookPacket" or endpoint in BATCH_ENDPOINTS:
            if self.settings.booking_journal is None:
                raise CarrierError("Booking blocked: configure LCS_BOOKING_JOURNAL first")
            from .models import Packet
            packets = [params] if endpoint == "bookPacket" else params.get("packets", [])
            if not isinstance(packets, list) or not 1 <= len(packets) <= 25:
                raise CarrierError("Invalid booking batch size")
            validated = [Packet.model_validate(packet) for packet in packets]
            try:
                await asyncio.to_thread(reserve, self.settings.booking_journal, self.settings.environment, self.settings.key,
                        [p.booked_packet_order_id for p in validated])
            except ReservationError as exc:
                raise CarrierError(str(exc)) from None
        params.update(api_key=self.settings.key, api_password=self.settings.password)
        url = BASES[self.settings.environment] + endpoint + "/format/json/"
        # No retries or redirects: GET-only endpoints embed secrets in query strings.
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(30, connect=10),
                                         follow_redirects=False, trust_env=False,
                                         transport=self.transport) as session:
                async with session.stream("GET" if endpoint in GET else "POST", url,
                         **({"params": params} if endpoint in GET else {"json": params}),
                         headers={"Accept": "application/json"}) as response:
                    if not 200 <= response.status_code < 300:
                        raise CarrierError(f"Carrier returned HTTP {response.status_code}. " +
                                           ("Write outcome may be unknown; verify before repeating." if write else "Check account access and request."))
                    body = bytearray()
                    async for chunk in response.aiter_bytes():
                        body.extend(chunk)
                        if len(body) > 8 * 1024 * 1024:
                            raise CarrierError("Carrier response exceeds 8 MiB. " + ("Write outcome unknown; verify before repeating." if write else "Narrow the request."))
                    data = json.loads(body, parse_constant=lambda _: (_ for _ in ()).throw(ValueError("Nonfinite JSON")))
        except (httpx.HTTPError, ValueError, RecursionError):
            raise CarrierError("Carrier transport or JSON failure. " +
                               ("Write outcome unknown; verify by order ID/CN before repeating." if write else "Try a smaller request or check connectivity.")) from None
        validate_response(endpoint, data, params)
        try:
            return redact(data, (self.settings.key, self.settings.password))
        except RecursionError:
            raise CarrierError("Carrier response nesting exceeds safe limits. Verify any write before repeating.") from None
