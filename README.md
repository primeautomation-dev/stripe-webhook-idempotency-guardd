# Stripe Webhook Idempotency Guard

Production-safe idempotency guard for Stripe webhooks.

Prevents duplicate charges, double emails, and inconsistent state caused by retries, crashes, and concurrent delivery.

---

## The Problem

Stripe webhooks are delivered **at least once**.

In real production systems this leads to:
- duplicate processing on retries
- partial execution + retry bugs
- race conditions on concurrent delivery
- replayed events triggering side effects again

Most webhook implementations (including AI-generated ones) are not safe under these conditions.

---

## The Solution

A minimal, database-backed idempotency guard with a strict state machine:

NOT_STARTED → PROCESSING → COMPLETED

yaml
Kodu kopyala

- Atomic lock acquisition
- Crash recovery via TTL expiration
- Exactly-once business effects
- Safe under concurrency and retries

---

## Usage

```python
with guard.protect(key=event.id, ttl_seconds=86400):
    handle_business_logic()
If the handler:

crashes → safe retry

runs concurrently → only one executes

is replayed → skipped automatically

Proof
Verified with real PostgreSQL concurrency tests, not mocks.

Tested scenarios:

concurrent delivery

crash + retry

replay protection

stress tests

See: tests/test_guard.py

