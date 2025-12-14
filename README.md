# Stripe Webhook Idempotency Guard

Production-safe idempotency guard for Stripe webhooks.

Prevents **duplicate charges, double emails, inconsistent state** caused by:
- webhook retries
- handler crashes
- concurrent delivery
- replayed events

This repository focuses on **correctness under failure**, not abstractions.

---

## The Problem

Stripe webhooks are **at-least-once delivered**.

In production this causes subtle and expensive bugs when handlers are written naively:

- A webhook times out → Stripe retries → **same event processed twice**
- Handler crashes after DB write → retry sends email again
- Two webhook requests arrive at the same time → race condition
- Old events are replayed → side effects happen again

Most AI-generated webhook code assumes:
- requests are processed once
- events arrive in order
- failures are rare

All of these assumptions are false.

---

## What This Guard Guarantees

This guard enforces **exactly-once business effects**.

### Guarantees
- Each webhook event’s side effects run **at most once**
- Safe under retries, crashes, and concurrent delivery
- Crash recovery via TTL-based lock expiration
- No duplicate charges, emails, or state transitions

### Non-Guarantees (by design)
- Handler code may execute more than once internally  
  (business effects remain exactly-once)
- Best-effort side effects (emails, analytics) may fail independently

---

## Core Idea

Treat webhooks as a **distributed event stream**, not an HTTP request.

Use a **database-backed idempotency lock** with a clear state machine:

NOT_STARTED → PROCESSING → COMPLETED
↑ |
└── crash / timeout (TTL expiry)

yaml
Kodu kopyala

Critical rule:

> **Business logic and “mark completed” must commit atomically.**

---

## Minimal Architecture

src/
├── guard.py # Idempotency context manager
├── storage.py # Storage interface
└── adapters/
└── postgres.py # PostgreSQL implementation

tests/
└── test_guard.py # Concurrency & crash tests (real Postgres)

yaml
Kodu kopyala

No agents.  
No prompt tricks.  
No background magic.

---

## Usage (Example)

```python
with guard.protect(key=event.id, ttl_seconds=86400):
    update_database()
    send_email()
    trigger_fulfillment()
If the handler:

crashes → safe retry

runs twice → side effects still happen once

runs concurrently → only one execution proceeds

Proof
This guard is verified with real PostgreSQL concurrency tests, not mocks.

Test coverage includes:

concurrent delivery (10–50 threads)

handler crash + retry

partial execution recovery

replay protection

stress tests

realistic Stripe timeout + duplicate scenario

See:
tests/test_guard.py

Run locally:

bash
Kodu kopyala
createdb idempotency_test
pytest tests/test_guard.py -v
Why This Exists
Most production Stripe incidents are not logic bugs —
they are failure-mode bugs.

This repository exists to:

document real webhook failure modes

provide a minimal, auditable solution

serve as a reference for production systems

expose weaknesses in naive AI-generated code

