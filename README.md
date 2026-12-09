# eco-retail-event-ledger

An offline, append-only retail ledger for stock receipts and point-of-sale transactions. Each event carries a source reference and timezone-aware occurrence time, and is linked to the prior event by a SHA-256 digest.

## Retail rules

- Stock receipts increase inventory by store and SKU.
- Sales require available stock, a unique sale ID within the store, a positive unit count, and a non-negative unit price in integer minor currency units.
- Event payloads are canonical JSON. Verification checks the sequence, digest chain, event schema, and replayed stock/sale invariants.
- Failed writes are rolled back; the ledger never partially records an invalid sale.

## Run the synthetic example

Python 3.11+ is required. The implementation uses only the standard library.

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -e .
.venv\Scripts\python -m eco_retail_event_ledger
```

The CLI writes a synthetic receipt and sale to a temporary SQLite database, prints the remaining stock, verifies the chain, and removes the database.

## Use the ledger

```python
from eco_retail_event_ledger import EcoRetailEventLedgerStore

ledger = EcoRetailEventLedgerStore("retail.sqlite")
ledger.receive_stock(
    store_id="store-17",
    sku="TEA-250",
    quantity=8,
    source_ref="receipt:PO-204",
    occurred_at="2026-05-01T10:30:00-04:00",
)
ledger.record_sale(
    store_id="store-17",
    sale_id="sale-1001",
    sku="TEA-250",
    quantity=3,
    unit_price_cents=425,
    currency="USD",
    source_ref="pos:register-2:txn-1001",
    occurred_at="2026-05-01T15:00:00Z",
)
print(ledger.inventory(store_id="store-17", sku="TEA-250"))  # 5
print(ledger.verify())  # True
```

Invalid domain values raise `ValueError`; invalid persisted history raises `LedgerIntegrityError` on reads/appends and makes `verify()` return `False`.

## Validate

```powershell
.venv\Scripts\python -m pip install -e '.[dev]'
python -m unittest discover -s tests -v
ruff check .
python -m compileall -q src tests
```

See [architecture](docs/architecture.md) and the [project page](docs/index.html).

## Scope and limitations

This is a local synthetic example, not a payment processor or a replacement for inventory controls. A plain hash chain is tamper-evident, not signed or authenticated; users with direct database write access can rewrite the full chain. Distributed coordination, external POS/ERP links, identity, and production hosting are out of scope.
