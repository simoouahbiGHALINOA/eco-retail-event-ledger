# Architecture: retail sales and stock integrity

## Domain boundary

The ledger handles two retail facts: `stock_received` and `sale_completed`. Both carry a store, SKU, source reference, and timezone-aware occurrence time. Sales additionally record a store-scoped sale ID, quantity, unit price in minor currency units, and currency. No payment authorization or external system calls occur.

## Write path

1. Validate identifiers, positive unit quantities, price/currency, and timestamp.
2. Begin a SQLite `IMMEDIATE` transaction so a stock check and its sale append are serialized against other ledger writers.
3. Replay the existing ledger, checking its sequence, canonical JSON, hashes, event schemas, sale uniqueness, and inventory sufficiency.
4. Apply the candidate event to the replayed state. An invalid sale rolls back without consuming stock or sequence numbers.
5. Append canonical JSON and its SHA-256 digest; the digest covers the event sequence, previous digest, and payload.

Receipts increase stock by `(store_id, sku)`; sales decrease it. `inventory()` derives the current quantity by replay, rather than trusting a separate mutable balance table.

## Read and verification path

`events()` returns the verified ordered history. `inventory()` returns a replayed quantity. Both refuse to serve invalid history with `LedgerIntegrityError`; `verify()` reports `False`. An empty ledger is valid.

## Persistence and boundaries

SQLite is the only persistence dependency; Python's standard library supplies hashing, JSON, timestamps, and database access. This project is intended for synthetic, local/offline use. The chain detects accidental or partial edits, but has no external anchor or signature and cannot authenticate who wrote an event. Direct database access can rewrite an entire chain. It does not provide tax rules, returns, reservations, payment processing, distributed locking, or a production access-control model.
