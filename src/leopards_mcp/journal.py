"""Fail-closed, local booking reservation ledger. No automatic release or replay."""
from __future__ import annotations
import hashlib
import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path


class ReservationError(RuntimeError):
    pass


def reserve(path: Path, environment: str, account_key: str, order_ids: list[str]) -> None:
    """Atomically reserve order IDs before sending any booking request.

    IDs are hashed, never stored as plain text. This is a local guard, not carrier
    idempotency. Multiple workers must use the same persistent database.
    """
    hashes = [hashlib.sha256(json.dumps([environment, account_key, value.strip().casefold()],
              ensure_ascii=False, separators=(",", ":")).encode()).hexdigest() for value in order_ids]
    if not hashes or len(hashes) != len(set(hashes)):
        raise ReservationError("Duplicate or missing booking order IDs")
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        pass
    except OSError:
        raise ReservationError("Booking journal unavailable; no shipment sent") from None
    else:
        os.close(fd)
    try:
        with closing(sqlite3.connect(path, timeout=10)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS reservations (id TEXT PRIMARY KEY)")
            db.executemany("INSERT INTO reservations (id) VALUES (?)", [(h,) for h in hashes])
    except sqlite3.IntegrityError:
        raise ReservationError("Order already reserved locally; reconcile with carrier before further action") from None
    except sqlite3.Error:
        raise ReservationError("Booking journal unavailable; no shipment sent") from None
