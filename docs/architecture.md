# Architecture

## Purpose

A durable event-ledger service using append-only records and deterministic integrity verification.

## Domain

The service is scoped to retail commerce products and order records.

## Persistence

Records use SQLite and immutable digest-linked event rows. Verification recomputes every digest in sequence order.

## Boundaries

External systems, identity providers, distributed transactions, and cloud hosting are intentionally not included.
