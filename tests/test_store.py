import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from eco_retail_event_ledger import EcoRetailEventLedgerStore, LedgerIntegrityError


class StoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.database = Path(self.temporary_directory.name) / "retail.sqlite"
        self.store = EcoRetailEventLedgerStore(self.database)

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def receive(
        self,
        quantity: int = 8,
        occurred_at: str = "2026-05-01T10:30:00-04:00",
    ) -> dict[str, object]:
        return self.store.receive_stock(
            store_id="store-17",
            sku="TEA-250",
            quantity=quantity,
            source_ref="receipt:PO-204",
            occurred_at=occurred_at,
        )

    def sale(self, **overrides: object) -> dict[str, object]:
        values: dict[str, object] = {
            "store_id": "store-17",
            "sale_id": "sale-1001",
            "sku": "TEA-250",
            "quantity": 3,
            "unit_price_cents": 425,
            "source_ref": "pos:register-2:txn-1001",
            "occurred_at": "2026-05-01T15:00:00Z",
        }
        values.update(overrides)
        return self.store.record_sale(**values)  # type: ignore[arg-type]

    def test_stock_sales_and_provenance_form_a_verified_chain(self) -> None:
        receipt = self.receive()
        sale = self.sale()

        self.assertEqual(receipt["sequence"], 1)
        self.assertEqual(sale["sequence"], 2)
        self.assertEqual(self.store.inventory(store_id="store-17", sku="TEA-250"), 5)
        self.assertEqual(self.store.events()[0]["payload"]["source_ref"], "receipt:PO-204")
        self.assertEqual(self.store.events()[0]["payload"]["occurred_at"], "2026-05-01T14:30:00Z")
        self.assertTrue(self.store.verify())

    def test_sale_cannot_exceed_stock_and_failed_append_is_not_committed(self) -> None:
        self.receive(quantity=2)

        with self.assertRaisesRegex(ValueError, "insufficient stock"):
            self.sale(quantity=3)

        self.assertEqual(len(self.store.events()), 1)
        self.assertEqual(self.store.inventory(store_id="store-17", sku="TEA-250"), 2)

    def test_invalid_values_and_naive_timestamps_are_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "positive integer"):
            self.receive(quantity=True)
        with self.assertRaises(TypeError):
            self.receive(occurred_at=123)  # type: ignore[arg-type]
        with self.assertRaisesRegex(ValueError, "include a timezone"):
            self.receive(occurred_at="2026-05-01T10:30:00")
        with self.assertRaisesRegex(ValueError, "non-negative integer"):
            self.sale(unit_price_cents=-1)
        self.assertEqual(self.store.events(), [])

    def test_sale_ids_are_unique_per_store_and_zero_price_is_valid(self) -> None:
        self.receive()
        self.sale(unit_price_cents=0)

        with self.assertRaisesRegex(ValueError, "already been recorded"):
            self.sale(quantity=1)

        self.assertTrue(self.store.verify())
        self.assertEqual(len(self.store.events()), 2)

    def test_tampering_breaks_verification_and_prevents_further_appends(self) -> None:
        self.receive()
        with closing(sqlite3.connect(self.database)) as connection, connection:
            connection.execute(
                "UPDATE events SET payload = ? WHERE sequence = 1",
                ('{"kind":"stock_received","quantity":900}',),
            )

        self.assertFalse(self.store.verify())
        with self.assertRaises(LedgerIntegrityError):
            self.store.inventory(store_id="store-17", sku="TEA-250")
        with self.assertRaises(LedgerIntegrityError):
            self.receive()


if __name__ == "__main__":
    unittest.main()
