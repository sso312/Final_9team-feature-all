"""LLM/runtime configuration from environment variables."""
from __future__ import annotations

import os


OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
OPENAI_TIMEOUT_SEC = float(os.getenv("OPENAI_TIMEOUT_SEC", "10"))

LLM_MAX_CONCURRENCY = int(os.getenv("LLM_MAX_CONCURRENCY", "6"))
LLM_ACQUIRE_TIMEOUT_SEC = float(os.getenv("LLM_ACQUIRE_TIMEOUT_SEC", "2"))

VIS_QUEUE_ENABLED = os.getenv("VIS_QUEUE_ENABLED", "1").strip() not in {"0", "false", "False"}
VIS_QUEUE_MAXSIZE = int(os.getenv("VIS_QUEUE_MAXSIZE", "200"))
VIS_QUEUE_WORKERS = int(os.getenv("VIS_QUEUE_WORKERS", "8"))
VIS_QUEUE_WAIT_TIMEOUT_SEC = float(os.getenv("VIS_QUEUE_WAIT_TIMEOUT_SEC", "5"))
VIS_QUEUE_PROCESS_TIMEOUT_SEC = float(os.getenv("VIS_QUEUE_PROCESS_TIMEOUT_SEC", "60"))

INTENT_CACHE_TTL_SEC = int(os.getenv("INTENT_CACHE_TTL_SEC", "600"))
RETRIEVAL_CACHE_TTL_SEC = int(os.getenv("RETRIEVAL_CACHE_TTL_SEC", "300"))
