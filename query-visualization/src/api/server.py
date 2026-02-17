from __future__ import annotations

import asyncio
import os
import time
from collections import defaultdict, deque
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from threading import Lock
from typing import Any, Dict, List, Optional

import pandas as pd
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, Field

from src.config.llm_config import (
    VIS_QUEUE_ENABLED,
    VIS_QUEUE_MAXSIZE,
    VIS_QUEUE_PROCESS_TIMEOUT_SEC,
    VIS_QUEUE_WAIT_TIMEOUT_SEC,
    VIS_QUEUE_WORKERS,
)
from src.db.oracle_client import fetch_all
from src.models.chart_spec import VisualizationResponse
from src.utils.logging import log_event, new_request_id

load_dotenv()

app = FastAPI(title="Query Visualization API")
MAX_ROWS = 10000
MAX_TEXT_LENGTH = 2000
RATE_LIMIT_PER_MIN = int(os.getenv("RATE_LIMIT_PER_MIN", "60"))
_RATE_WINDOW_SEC = 60
_RATE_BUCKETS: dict[str, deque[float]] = defaultdict(deque)
_RATE_LOCK = Lock()


def _memory_usage_mb() -> Optional[float]:
    try:
        import psutil

        process = psutil.Process(os.getpid())
        return round(process.memory_info().rss / (1024 * 1024), 2)
    except Exception:
        return None


@dataclass
class _VisualizeTask:
    request_id: str
    user_query: str
    sql: str
    df: pd.DataFrame
    include_insight: bool
    enqueued_at: float
    future: asyncio.Future


class _VisualizeQueue:
    def __init__(
        self,
        *,
        maxsize: int,
        workers: int,
        enqueue_timeout_sec: float,
        process_timeout_sec: float,
    ) -> None:
        self.maxsize = maxsize
        self.workers = workers
        self.enqueue_timeout_sec = enqueue_timeout_sec
        self.process_timeout_sec = process_timeout_sec

        self._queue: asyncio.Queue[_VisualizeTask] = asyncio.Queue(maxsize=maxsize)
        self._executor = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="qv-worker")
        self._worker_tasks: List[asyncio.Task] = []
        self._started = False
        self._lock = asyncio.Lock()

        self._submitted = 0
        self._completed = 0
        self._rejected = 0
        self._timed_out = 0
        self._failed = 0
        self._inflight = 0
        self._queue_wait_total_ms = 0.0
        self._queue_wait_max_ms = 0.0

    async def start(self) -> None:
        async with self._lock:
            if self._started:
                return
            self._worker_tasks = [asyncio.create_task(self._worker_loop(i)) for i in range(self.workers)]
            self._started = True
            log_event(
                "queue.start",
                {
                    "workers": self.workers,
                    "maxsize": self.maxsize,
                    "enqueue_timeout_sec": self.enqueue_timeout_sec,
                    "process_timeout_sec": self.process_timeout_sec,
                },
            )

    async def stop(self) -> None:
        async with self._lock:
            if not self._started:
                return
            for task in self._worker_tasks:
                task.cancel()
            await asyncio.gather(*self._worker_tasks, return_exceptions=True)
            self._executor.shutdown(wait=False, cancel_futures=True)
            self._worker_tasks = []
            self._started = False
            log_event("queue.stop", {})

    async def submit(self, task: _VisualizeTask) -> VisualizationResponse:
        if not self._started:
            await self.start()

        if self._queue.full():
            self._rejected += 1
            raise HTTPException(
                status_code=429,
                detail={
                    "code": "QUEUE_SATURATED",
                    "message": f"visualize queue is full ({self.maxsize})",
                },
            )

        try:
            await asyncio.wait_for(self._queue.put(task), timeout=self.enqueue_timeout_sec)
            self._submitted += 1
        except asyncio.TimeoutError as exc:
            self._rejected += 1
            raise HTTPException(
                status_code=429,
                detail={
                    "code": "QUEUE_ENQUEUE_TIMEOUT",
                    "message": f"queue enqueue timeout ({self.enqueue_timeout_sec}s)",
                },
            ) from exc

        try:
            result = await asyncio.wait_for(task.future, timeout=self.process_timeout_sec)
            return result
        except asyncio.TimeoutError as exc:
            self._timed_out += 1
            raise HTTPException(
                status_code=504,
                detail={
                    "code": "QUEUE_PROCESS_TIMEOUT",
                    "message": f"processing timeout ({self.process_timeout_sec}s)",
                },
            ) from exc

    async def _worker_loop(self, worker_id: int) -> None:
        while True:
            task = await self._queue.get()
            self._inflight += 1
            wait_ms = round((time.perf_counter() - task.enqueued_at) * 1000.0, 2)
            self._queue_wait_total_ms += wait_ms
            self._queue_wait_max_ms = max(self._queue_wait_max_ms, wait_ms)
            loop = asyncio.get_running_loop()

            try:
                result = await loop.run_in_executor(
                    self._executor,
                    self._run_analysis,
                    task.request_id,
                    task.user_query,
                    task.sql,
                    task.df,
                    task.include_insight,
                )
                self._completed += 1
                if not task.future.done():
                    task.future.set_result(result)
            except Exception as exc:
                self._failed += 1
                if not task.future.done():
                    task.future.set_exception(exc)
                log_event(
                    "queue.worker.error",
                    {
                        "worker_id": worker_id,
                        "request_id": task.request_id,
                        "error": str(exc),
                    },
                    level="error",
                )
            finally:
                self._inflight -= 1
                self._queue.task_done()

    @staticmethod
    def _run_analysis(
        request_id: str,
        user_query: str,
        sql: str,
        df: pd.DataFrame,
        include_insight: bool,
    ) -> VisualizationResponse:
        from src.agent.analysis_agent import analyze_and_visualize

        return analyze_and_visualize(
            user_query,
            sql,
            df,
            request_id=request_id,
            include_insight=include_insight,
        )

    def metrics(self) -> Dict[str, Any]:
        avg_wait = round(self._queue_wait_total_ms / self._submitted, 2) if self._submitted else 0.0
        return {
            "maxsize": self.maxsize,
            "workers": self.workers,
            "depth": self._queue.qsize(),
            "inflight": self._inflight,
            "submitted": self._submitted,
            "completed": self._completed,
            "rejected": self._rejected,
            "timed_out": self._timed_out,
            "failed": self._failed,
            "avg_queue_wait_ms": avg_wait,
            "max_queue_wait_ms": round(self._queue_wait_max_ms, 2),
        }


VIS_QUEUE = _VisualizeQueue(
    maxsize=VIS_QUEUE_MAXSIZE,
    workers=VIS_QUEUE_WORKERS,
    enqueue_timeout_sec=VIS_QUEUE_WAIT_TIMEOUT_SEC,
    process_timeout_sec=VIS_QUEUE_PROCESS_TIMEOUT_SEC,
)


class VisualizeRequest(BaseModel):
    user_query: str = Field(..., min_length=1, max_length=MAX_TEXT_LENGTH)
    sql: str = Field(..., min_length=1, max_length=MAX_TEXT_LENGTH)
    rows: List[Dict[str, Any]]
    include_insight: bool = True


def _validate_payload(req: VisualizeRequest) -> None:
    if len(req.rows) > MAX_ROWS:
        raise HTTPException(
            status_code=413,
            detail={"code": "ROWS_LIMIT_EXCEEDED", "message": f"rows size must be <= {MAX_ROWS}"},
        )
    if req.rows and not isinstance(req.rows[0], dict):
        raise HTTPException(
            status_code=422,
            detail={"code": "INVALID_ROWS", "message": "rows must be a list of objects"},
        )


def _apply_rate_limit(request: Request) -> None:
    client_ip = request.client.host if request.client else "unknown"
    user_id = request.headers.get("x-user-id", "").strip() or client_ip
    key = f"visualize:{user_id}"
    now = time.time()
    with _RATE_LOCK:
        bucket = _RATE_BUCKETS[key]
        while bucket and now - bucket[0] > _RATE_WINDOW_SEC:
            bucket.popleft()
        if len(bucket) >= RATE_LIMIT_PER_MIN:
            retry_after = max(1, int(_RATE_WINDOW_SEC - (now - bucket[0])))
            raise HTTPException(
                status_code=429,
                detail={
                    "code": "RATE_LIMITED",
                    "message": f"too many requests: limit={RATE_LIMIT_PER_MIN}/min",
                    "retry_after_sec": retry_after,
                },
            )
        bucket.append(now)


@app.get("/health")
def health_check() -> dict:
    return {"status": "ok"}


@app.on_event("startup")
async def _on_startup() -> None:
    if VIS_QUEUE_ENABLED:
        await VIS_QUEUE.start()


@app.on_event("shutdown")
async def _on_shutdown() -> None:
    if VIS_QUEUE_ENABLED:
        await VIS_QUEUE.stop()


@app.get("/metrics")
def metrics() -> dict:
    return {
        "queue_enabled": VIS_QUEUE_ENABLED,
        "queue": VIS_QUEUE.metrics() if VIS_QUEUE_ENABLED else None,
        "process_memory_rss_mb": _memory_usage_mb(),
    }


@app.get("/db-test")
def db_test() -> dict:
    try:
        rows = fetch_all("SELECT * from sso.patients where rownum = 1")
        return {"ok": True, "rows": rows}
    except Exception as exc:  # pragma: no cover
        log_event("db.test.error", {"error": str(exc)}, level="error")
        raise HTTPException(
            status_code=500,
            detail={"code": "DB_TEST_FAILED", "message": str(exc)},
        ) from exc


@app.post("/visualize", response_model=VisualizationResponse)
async def visualize(req: VisualizeRequest, request: Request) -> VisualizationResponse:
    _apply_rate_limit(request)
    _validate_payload(req)
    request_id = new_request_id()
    df = pd.DataFrame(req.rows)
    log_event(
        "request.visualize",
        {
            "request_id": request_id,
            "row_count": len(req.rows),
            "column_count": len(df.columns),
        },
    )

    if not VIS_QUEUE_ENABLED:
        from src.agent.analysis_agent import analyze_and_visualize

        return analyze_and_visualize(
            req.user_query,
            req.sql,
            df,
            request_id=request_id,
            include_insight=req.include_insight,
        )

    loop = asyncio.get_running_loop()
    queue_task = _VisualizeTask(
        request_id=request_id,
        user_query=req.user_query,
        sql=req.sql,
        df=df,
        include_insight=req.include_insight,
        enqueued_at=time.perf_counter(),
        future=loop.create_future(),
    )
    return await VIS_QUEUE.submit(queue_task)

