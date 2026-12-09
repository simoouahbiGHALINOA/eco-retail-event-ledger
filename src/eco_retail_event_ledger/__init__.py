"""Offline retail sale and stock event ledger."""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class LedgerIntegrityError(RuntimeError):
    """Raised when persisted retail history is malformed or has been altered."""


def _text(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty string")
    return value.strip()


def _positive_integer(value: object, field: str) -> int:
    if type(value) is not int or value <= 0:
        raise ValueError(f"{field} must be a positive integer")
    return value


def _timestamp(value: object) -> str:
    if not isinstance(value, str):
        raise ValueError("occurred_at must be an ISO-8601 timestamp with a timezone")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error:
        raise ValueError("occurred_at must be an ISO-8601 timestamp with a timezone") from error
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("occurred_at must include a timezone")
    return parsed.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _canonical(payload: dict[str, object]) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


class EcoRetailEventLedgerStore:
    """Append-only ledger for received stock and completed retail sales.

    Every event records a source reference and event time. The event digest commits
    to its sequence, prior digest, and canonical JSON payload.
    """

    def __init__(self, database: str | Path) -> None:
        self.database = str(database)
        with closing(sqlite3.connect(self.database)) as connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS events "
                "(sequence INTEGER PRIMARY KEY, payload TEXT NOT NULL, digest TEXT NOT NULL)"
            )

    def receive_stock(
        self,
        *,
        store_id: str,
        sku: str,
        quantity: int,
        source_ref: str,
        occurred_at: str,
    ) -> dict[str, object]:
        payload: dict[str, object] = {
            "kind": "stock_received",
            "store_id": _text(store_id, "store_id"),
            "sku": _text(sku, "sku"),
            "quantity": _positive_integer(quantity, "quantity"),
            "source_ref": _text(source_ref, "source_ref"),
            "occurred_at": _timestamp(occurred_at),
        }
        return self._append(payload)

    def record_sale(
        self,
        *,
        store_id: str,
        sale_id: str,
        sku: str,
        quantity: int,
        unit_price_cents: int,
        source_ref: str,
        occurred_at: str,
        currency: str = "USD",
    ) -> dict[str, object]:
        if type(unit_price_cents) is not int or unit_price_cents < 0:
            raise ValueError("unit_price_cents must be a non-negative integer")
        currency = _text(currency, "currency").upper()
        if not re.fullmatch(r"[A-Z]{3}", currency):
            raise ValueError("currency must be a three-letter ISO-style code")
        payload: dict[str, object] = {
            "kind": "sale_completed",
            "store_id": _text(store_id, "store_id"),
            "sale_id": _text(sale_id, "sale_id"),
            "sku": _text(sku, "sku"),
            "quantity": _positive_integer(quantity, "quantity"),
            "unit_price_cents": unit_price_cents,
            "currency": currency,
            "source_ref": _text(source_ref, "source_ref"),
            "occurred_at": _timestamp(occurred_at),
        }
        return self._append(payload)

    def inventory(self, *, store_id: str, sku: str) -> int:
        store_id = _text(store_id, "store_id")
        sku = _text(sku, "sku")
        connection = sqlite3.connect(self.database)
        try:
            _, stock, _ = self._read_history(connection)
            return stock.get((store_id, sku), 0)
        except (sqlite3.DatabaseError, ValueError, KeyError, TypeError) as error:
            raise LedgerIntegrityError("retail event history is invalid") from error
        finally:
            connection.close()

    def events(self) -> list[dict[str, object]]:
        connection = sqlite3.connect(self.database)
        try:
            records, _, _ = self._read_history(connection)
            return records
        except (sqlite3.DatabaseError, ValueError, KeyError, TypeError) as error:
            raise LedgerIntegrityError("retail event history is invalid") from error
        finally:
            connection.close()

    def verify(self) -> bool:
        connection = sqlite3.connect(self.database)
        try:
            self._read_history(connection)
            return True
        except (sqlite3.DatabaseError, ValueError, KeyError, TypeError, json.JSONDecodeError):
            return False
        finally:
            connection.close()

    def _append(self, payload: dict[str, object]) -> dict[str, object]:
        connection = sqlite3.connect(self.database, timeout=10)
        try:
            connection.execute("BEGIN IMMEDIATE")
            try:
                records, stock, sales = self._read_history(connection)
            except (sqlite3.DatabaseError, ValueError, KeyError, TypeError) as error:
                raise LedgerIntegrityError("retail event history is invalid") from error
            self._apply(payload, stock, sales)
            sequence = len(records) + 1
            previous = "0" * 64 if not records else str(records[-1]["digest"])
            encoded = _canonical(payload)
            digest = hashlib.sha256(
                f"{sequence}\0{previous}\0{encoded}".encode("utf-8")
            ).hexdigest()
            connection.execute(
                "INSERT INTO events(sequence, payload, digest) VALUES (?, ?, ?)",
                (sequence, encoded, digest),
            )
            connection.commit()
            return {"sequence": sequence, "payload": payload, "digest": digest}
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _read_history(
        self, connection: sqlite3.Connection
    ) -> tuple[list[dict[str, object]], dict[tuple[str, str], int], set[tuple[str, str]]]:
        rows = connection.execute(
            "SELECT sequence, payload, digest FROM events ORDER BY sequence"
        ).fetchall()
        records: list[dict[str, object]] = []
        stock: dict[tuple[str, str], int] = {}
        sales: set[tuple[str, str]] = set()
        previous = "0" * 64
        for expected_sequence, (sequence, encoded, digest) in enumerate(rows, start=1):
            if sequence != expected_sequence:
                raise ValueError("event sequence is not contiguous")
            payload = json.loads(encoded)
            if not isinstance(payload, dict) or _canonical(payload) != encoded:
                raise ValueError("event payload is not canonical JSON")
            expected_digest = hashlib.sha256(
                f"{sequence}\0{previous}\0{encoded}".encode("utf-8")
            ).hexdigest()
            if digest != expected_digest:
                raise ValueError("event digest does not match")
            self._apply(payload, stock, sales)
            records.append({"sequence": sequence, "payload": payload, "digest": digest})
            previous = digest
        return records, stock, sales

    @staticmethod
    def _apply(
        payload: dict[str, Any],
        stock: dict[tuple[str, str], int],
        sales: set[tuple[str, str]],
    ) -> None:
        kind = payload.get("kind")
        store_id = _text(payload.get("store_id"), "store_id")
        sku = _text(payload.get("sku"), "sku")
        _text(payload.get("source_ref"), "source_ref")
        _timestamp(payload.get("occurred_at"))
        key = (store_id, sku)
        quantity = _positive_integer(payload.get("quantity"), "quantity")
        if kind == "stock_received":
            expected = {
                "kind", "store_id", "sku", "quantity", "source_ref", "occurred_at"
            }
            if payload.keys() != expected:
                raise ValueError("stock event fields are invalid")
            stock[key] = stock.get(key, 0) + quantity
            return
        if kind == "sale_completed":
            expected = {
                "kind", "store_id", "sale_id", "sku", "quantity", "unit_price_cents",
                "currency", "source_ref", "occurred_at",
            }
            if payload.keys() != expected:
                raise ValueError("sale event fields are invalid")
            sale_id = _text(payload.get("sale_id"), "sale_id")
            sale_key = (store_id, sale_id)
            price = payload.get("unit_price_cents")
            currency = payload.get("currency")
            if type(price) is not int or price < 0:
                raise ValueError("unit_price_cents must be a non-negative integer")
            if not isinstance(currency, str) or not re.fullmatch(r"[A-Z]{3}", currency):
                raise ValueError("currency must be a three-letter uppercase code")
            if sale_key in sales:
                raise ValueError("sale_id has already been recorded for this store")
            if stock.get(key, 0) < quantity:
                raise ValueError(f"insufficient stock for {store_id}/{sku}")
            stock[key] -= quantity
            sales.add(sale_key)
            return
        raise ValueError(f"unsupported retail event kind: {kind!r}")


__all__ = ["EcoRetailEventLedgerStore", "LedgerIntegrityError"]
