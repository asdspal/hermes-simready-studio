"""Bounded retry for transient network failures (R-072).

``with_retry(fn, ...)`` calls ``fn`` and, on a transient failure whose HTTP
status is in ``retry_on``, sleeps ``delays[i]`` and retries, up to ``attempts``
total and ``cap`` seconds of sleeps. A ``Retry-After`` header (seconds) wins
over the fixed delay. The sleeper is injected so tests never actually wait.
"""

from __future__ import annotations

import time

sleep = time.sleep


class RetryExhausted(Exception):
    """All attempts exhausted; carries the last exception."""

    def __init__(self, last):
        self.last = last
        super().__init__(f"retry exhausted: {last}")


def with_retry(
    fn,
    attempts=3,
    delays=(0.4, 1.2, 3.6),
    cap=12.0,
    retry_on=(429, 500, 502, 503, 504),
):
    last = None
    total_slept = 0.0
    for attempt in range(attempts):
        try:
            return fn()
        except Exception as exc:  # noqa: BLE001 - classify by status below
            last = exc
            status = getattr(exc, "status", None)
            if attempt + 1 >= attempts or status not in retry_on:
                raise
            delay = getattr(exc, "retry_after", None)
            if delay is None or delay <= 0:
                delay = delays[min(attempt, len(delays) - 1)]
            delay = min(float(delay), cap - total_slept)
            if delay < 0:
                raise
            sleep(delay)
            total_slept += delay
    raise RetryExhausted(last)
