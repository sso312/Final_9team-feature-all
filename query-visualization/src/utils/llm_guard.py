"""Concurrency guard for LLM calls."""
from __future__ import annotations

from threading import BoundedSemaphore

from src.config.llm_config import LLM_ACQUIRE_TIMEOUT_SEC, LLM_MAX_CONCURRENCY


_LLM_SEMAPHORE = BoundedSemaphore(max(1, LLM_MAX_CONCURRENCY))


def run_with_llm_slot(fn, *args, **kwargs):
    acquired = _LLM_SEMAPHORE.acquire(timeout=LLM_ACQUIRE_TIMEOUT_SEC)
    if not acquired:
        raise RuntimeError("LLM concurrency limit reached")
    try:
        return fn(*args, **kwargs)
    finally:
        _LLM_SEMAPHORE.release()
