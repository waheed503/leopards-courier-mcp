"""Optional LCS Push API receiver; intentionally separate from the merchant MCP."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import sqlite3
import re
from contextlib import closing
from datetime import datetime
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route
from starlette.concurrency import run_in_threadpool

STATUS_NAMES = {"RC": "Consignment booked", "AC": "Assigned to courier", "DV": "Delivered",
    "PN1": "First forward attempt", "PN2": "Second forward attempt", "RO": "Being returned",
    "RN1": "First reverse attempt", "RN2": "Second reverse attempt", "RW": "Returned to warehouse",
    "DW": "Delivered to warehouse", "RS": "Returned to shipper", "DR": "Delivered to vendor",
    "AR": "Arrived at station", "DP": "Dispatched", "NR": "Ready for return", "SP": "Shipment picked"}
TERMINAL = {"DV", "RW", "DW", "RS", "DR"}

class Event(BaseModel):
    model_config = ConfigDict(extra="ignore")
    cn_number: str = Field(min_length=1, max_length=32, pattern=r"^[A-Za-z0-9]+$")
    status: str = Field(min_length=1, max_length=100)
    receiver_name: str = Field(max_length=500)
    reason: str = Field(max_length=1000)
    activity_date: str = Field(max_length=19)

class Batch(BaseModel):
    data: Annotated[list[Event], Field(min_length=1, max_length=500)]


def store_events(path: Path, events: list[Event]) -> None:
    # Persist only CN, status and date; do not store receiver names or free-text reasons.
    with closing(sqlite3.connect(path, timeout=10)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS events (event_id TEXT PRIMARY KEY, cn TEXT NOT NULL, status TEXT NOT NULL, activity_date TEXT NOT NULL)")
        for event in events:
            if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}:[0-9]{2}", event.activity_date):
                raise ValueError("Invalid timestamp")
            ts = datetime.strptime(event.activity_date, "%Y-%m-%d %H:%M:%S").isoformat(sep=" ")
            key = hashlib.sha256(json.dumps([event.cn_number, event.status, ts], separators=(",", ":")).encode()).hexdigest()
            db.execute("INSERT OR IGNORE INTO events VALUES (?, ?, ?, ?)", (key, event.cn_number, event.status, ts))


def create_app(secret: str, path: Path, header: str = "X-LCS-Webhook-Secret") -> Starlette:
    if len(secret) < 32 or not secret.isascii() or any(ord(c) < 33 or ord(c) > 126 for c in secret):
        raise ValueError("Webhook secret must contain at least 32 characters")

    if not re.fullmatch(r"[A-Za-z0-9!#$%&' *+.^_`|~-]+".replace(" ", ""), header):
        raise ValueError("Invalid webhook header name")

    async def callback(request: Request):
        values = request.headers.getlist(header)
        if len(values) != 1 or not hmac.compare_digest(values[0].encode(), secret.encode()):
            return JSONResponse([{"status": 0, "errors": ["Unauthorized"]}], status_code=401)
        try:
            body = bytearray()
            async for chunk in request.stream():
                body.extend(chunk)
                if len(body) > 1024 * 1024:
                    raise ValueError("Request too large")
            batch = Batch.model_validate_json(body)
            await run_in_threadpool(store_events, path, batch.data)
        except (ValidationError, ValueError):
            return JSONResponse([{"status": 0, "errors": ["Invalid payload"]}], status_code=400)
        except sqlite3.Error:
            return JSONResponse([{"status": 0, "errors": ["Temporary storage failure"]}], status_code=503)
        return JSONResponse([{"status": 1, "errors": []}], status_code=202)

    return Starlette(routes=[Route("/webhooks/leopards", callback, methods=["POST"])])


def main():
    import uvicorn
    os.umask(0o077)
    app = create_app(os.environ["LCS_WEBHOOK_SECRET"], Path(os.getenv("LCS_WEBHOOK_DB", "events.sqlite3")),
                     os.getenv("LCS_WEBHOOK_HEADER", "X-LCS-Webhook-Secret"))
    uvicorn.run(app, host="127.0.0.1", port=8001, access_log=False)
