# tests/test_guard.py
"""
Concurrency and crash-safety tests for IdempotencyGuard.

Uses real PostgreSQL to catch atomicity and race-condition bugs.
"""

import pytest
import psycopg2
import threading
import time
from datetime import datetime
from src.guard import IdempotencyGuard, IdempotencyConflict, ProcessingState
from src.adapters.postgres import PostgresStorage

TEST_DB = "postgresql://localhost/idempotency_test"


@pytest.fixture(scope="function")
def storage():
    conn = psycopg2.connect(TEST_DB)
    with conn.cursor() as cur:
        cur.execute("DROP TABLE IF EXISTS idempotency_keys")
        cur.execute("""
            CREATE TABLE idempotency_keys (
                key VARCHAR(255) PRIMARY KEY,
                state VARCHAR(50) NOT NULL,
                created_at TIMESTAMP NOT NULL DEFAULT NOW(),
                expires_at TIMESTAMP NOT NULL,
                completed_at TIMESTAMP
            )
        """)
        cur.execute("CREATE INDEX idx_expires_at ON idempotency_keys(expires_at)")
        conn.commit()
    conn.close()
    return PostgresStorage(TEST_DB)


@pytest.fixture
def guard(storage):
    return IdempotencyGuard(storage)


class Counter:
    def __init__(self):
        self.n = 0
        self.lock = threading.Lock()

    def inc(self):
        with self.lock:
            self.n += 1

    def value(self):
        with self.lock:
            return self.n


def test_runs_once(guard, storage):
    c = Counter()
    key = "evt_once"

    with guard.protect(key, ttl_seconds=60):
        c.inc()

    assert c.value() == 1
    assert storage.get_state(key) == ProcessingState.COMPLETED


def test_duplicate_skipped(guard, storage):
    c = Counter()
    key = "evt_dup"

    with guard.protect(key, ttl_seconds=60):
        c.inc()

    with guard.protect(key, ttl_seconds=60):
        c.inc()  # should not run

    assert c.value() == 1


def test_concurrent_only_one_executes(guard, storage):
    c = Counter()
    key = "evt_concurrent"
    threads = []
    barrier = threading.Barrier(10)

    def worker():
        try:
            barrier.wait()
            with guard.protect(key, ttl_seconds=60):
                c.inc()
                time.sleep(0.1)
        except IdempotencyConflict:
            pass

    for _ in range(10):
        t = threading.Thread(target=worker)
        threads.append(t)
        t.start()

    for t in threads:
        t.join()

    assert c.value() == 1
    assert storage.get_state(key) == ProcessingState.COMPLETED


def test_crash_then_retry(guard, storage):
    c = Counter()
    key = "evt_crash"

    try:
        with guard.protect(key, ttl_seconds=1):
            c.inc()
            raise RuntimeError("crash")
    except RuntimeError:
        pass

    assert c.value() == 1
    time.sleep(1.5)

    with guard.protect(key, ttl_seconds=60):
        c.inc()

    assert c.value() == 2
    assert storage.get_state(key) == ProcessingState.COMPLETED


def test_completed_blocks_retries(guard, storage):
    c = Counter()
    key = "evt_done"

    with guard.protect(key, ttl_seconds=60):
        c.inc()

    for _ in range(5):
        with guard.protect(key, ttl_seconds=60):
            c.inc()

    assert c.value() == 1
