"""Domain persistence and integrity engine for Retail commerce."""

import hashlib
import json
import sqlite3
from pathlib import Path


class EcoRetailEventLedgerStore:
    def __init__(self, database: str | Path) -> None:
        self.database = str(database)
        connection = sqlite3.connect(self.database)
        connection.execute(
            "CREATE TABLE IF NOT EXISTS events "
            "(sequence INTEGER PRIMARY KEY, payload TEXT NOT NULL, digest TEXT NOT NULL)"
        )
        connection.commit()
        connection.close()

    def append(self, payload: dict[str, object]) -> dict[str, object]:
        encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        connection = sqlite3.connect(self.database)
        try:
            row = connection.execute(
                "SELECT sequence, digest FROM events ORDER BY sequence DESC LIMIT 1"
            ).fetchone()
            sequence = 1 if row is None else row[0] + 1
            previous = "0" * 64 if row is None else row[1]
            digest = hashlib.sha256(
                f"{sequence}{previous}{encoded}".encode()
            ).hexdigest()
            connection.execute(
                "INSERT INTO events(sequence, payload, digest) VALUES (?, ?, ?)",
                (sequence, encoded, digest),
            )
            connection.commit()
        finally:
            connection.close()
        return {"sequence": sequence, "payload": payload, "digest": digest}

    def verify(self) -> bool:
        previous = "0" * 64
        connection = sqlite3.connect(self.database)
        try:
            rows = connection.execute(
                "SELECT sequence, payload, digest FROM events ORDER BY sequence"
            ).fetchall()
        finally:
            connection.close()
        for sequence, payload, digest in rows:
            calculated = hashlib.sha256(
                f"{sequence}{previous}{payload}".encode()
            ).hexdigest()
            if digest != calculated:
                return False
            previous = digest
        return True
