"""Run a synthetic stock receipt and retail sale."""

from tempfile import TemporaryDirectory
from pathlib import Path

from . import EcoRetailEventLedgerStore


def main() -> None:
    with TemporaryDirectory() as directory:
        store = EcoRetailEventLedgerStore(Path(directory) / "retail.sqlite")
        store.receive_stock(
            store_id="demo-store",
            sku="COFFEE-01",
            quantity=12,
            source_ref="demo:receipt-1",
            occurred_at="2026-01-15T09:00:00Z",
        )
        store.record_sale(
            store_id="demo-store",
            sale_id="demo-sale-1",
            sku="COFFEE-01",
            quantity=2,
            unit_price_cents=599,
            source_ref="demo:pos-1",
            occurred_at="2026-01-15T09:15:00Z",
        )
        print(f"events={len(store.events())}")
        print(f"remaining_stock={store.inventory(store_id='demo-store', sku='COFFEE-01')}")
        print(f"verified={store.verify()}")


if __name__ == "__main__":
    main()
