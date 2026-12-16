"""Retry policy for failed tasks."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RetryPolicy:
    max_attempts: int = 2
    backoff_s: float = 0.0

    def should_retry(self, attempts: int) -> bool:
        return int(attempts) < max(1, int(self.max_attempts))
