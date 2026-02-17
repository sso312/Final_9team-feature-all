from __future__ import annotations

import json
import os
import statistics
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Dict, List
from urllib import error, request


ROOT = Path(__file__).resolve().parents[1]
REPORT_PATH = ROOT / "reports" / "loadtest_queue_compare_1000.json"
BASE_URL = os.getenv("BENCH_BASE_URL", "http://127.0.0.1:8080")
TOTAL_REQUESTS = int(os.getenv("BENCH_TOTAL_REQUESTS", "1000"))
CONCURRENCY = int(os.getenv("BENCH_CONCURRENCY", "100"))
PORT = os.getenv("BENCH_PORT", "8080")

PAYLOAD = {
    "user_query": "Show monthly mortality trend by gender",
    "sql": "SELECT icu_admit_month, mortality_rate, gender FROM sample",
    "include_insight": False,
    "rows": [
        {"icu_admit_month": "2024-01", "mortality_rate": 0.12, "gender": "M"},
        {"icu_admit_month": "2024-02", "mortality_rate": 0.10, "gender": "F"},
        {"icu_admit_month": "2024-03", "mortality_rate": 0.15, "gender": "M"},
        {"icu_admit_month": "2024-04", "mortality_rate": 0.11, "gender": "F"},
    ],
}


def _percentile(values: List[float], q: float) -> float:
    if not values:
        return 0.0
    if len(values) == 1:
        return values[0]
    values_sorted = sorted(values)
    idx = (len(values_sorted) - 1) * q
    lo = int(idx)
    hi = min(lo + 1, len(values_sorted) - 1)
    frac = idx - lo
    return values_sorted[lo] * (1 - frac) + values_sorted[hi] * frac


def _http_get_json(url: str, timeout: float = 2.0) -> Dict[str, Any]:
    req = request.Request(url, method="GET")
    with request.urlopen(req, timeout=timeout) as resp:
        body = resp.read().decode("utf-8")
        return json.loads(body)


def _wait_for_health(timeout_sec: float = 40.0) -> None:
    deadline = time.time() + timeout_sec
    last_error: Exception | None = None
    while time.time() < deadline:
        try:
            data = _http_get_json(f"{BASE_URL}/health", timeout=1.0)
            if data.get("status") == "ok":
                return
        except Exception as exc:
            last_error = exc
        time.sleep(0.4)
    raise RuntimeError(f"health check timeout: {last_error}")


def _fetch_metrics_with_retry(timeout_sec: float = 20.0) -> Dict[str, Any]:
    deadline = time.time() + timeout_sec
    last_error: Exception | None = None
    while time.time() < deadline:
        try:
            return _http_get_json(f"{BASE_URL}/metrics", timeout=2.0)
        except Exception as exc:
            last_error = exc
            time.sleep(0.5)
    return {"error": f"metrics_fetch_timeout: {last_error}"}


def _process_rss_mb(pid: int) -> float:
    try:
        import psutil

        return round(psutil.Process(pid).memory_info().rss / (1024 * 1024), 2)
    except Exception:
        return 0.0


def _start_server(queue_enabled: bool) -> subprocess.Popen:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT)
    env["VIS_QUEUE_ENABLED"] = "1" if queue_enabled else "0"
    env.setdefault("RATE_LIMIT_PER_MIN", "300")
    env.setdefault("OPENAI_TIMEOUT_SEC", "10")
    env.setdefault("LLM_MAX_CONCURRENCY", "6")
    env.setdefault("VIS_QUEUE_MAXSIZE", "200")
    env.setdefault("VIS_QUEUE_WORKERS", "8")
    env.setdefault("VIS_QUEUE_WAIT_TIMEOUT_SEC", "5")
    env.setdefault("VIS_QUEUE_PROCESS_TIMEOUT_SEC", "20")

    cmd = [
        sys.executable,
        "-m",
        "uvicorn",
        "src.api.server:app",
        "--host",
        "127.0.0.1",
        "--port",
        PORT,
        "--log-level",
        "warning",
    ]
    return subprocess.Popen(
        cmd,
        cwd=ROOT,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def _stop_server(proc: subprocess.Popen) -> None:
    if proc.poll() is not None:
        return
    proc.terminate()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()
    time.sleep(1.0)


def _post_visualize(i: int) -> Dict[str, Any]:
    body = json.dumps(PAYLOAD).encode("utf-8")
    req = request.Request(
        f"{BASE_URL}/visualize",
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "x-user-id": f"bench-user-{i % CONCURRENCY}",
        },
    )
    t0 = time.perf_counter()
    status = 0
    err = None
    try:
        with request.urlopen(req, timeout=25) as resp:
            status = resp.status
            _ = resp.read()
    except error.HTTPError as exc:
        status = exc.code
    except Exception as exc:  # pragma: no cover
        err = str(exc)
    latency_ms = (time.perf_counter() - t0) * 1000.0
    return {"status": status, "latency_ms": latency_ms, "error": err}


def _run_load() -> Dict[str, Any]:
    statuses: Dict[str, int] = {}
    latencies: List[float] = []
    errors = 0
    t0 = time.perf_counter()

    with ThreadPoolExecutor(max_workers=CONCURRENCY) as executor:
        futures = [executor.submit(_post_visualize, i) for i in range(TOTAL_REQUESTS)]
        for fut in as_completed(futures):
            result = fut.result()
            status_key = str(result["status"])
            statuses[status_key] = statuses.get(status_key, 0) + 1
            latencies.append(result["latency_ms"])
            if result["error"]:
                errors += 1

    elapsed_sec = time.perf_counter() - t0
    count_200 = statuses.get("200", 0)

    return {
        "total_requests": TOTAL_REQUESTS,
        "concurrency": CONCURRENCY,
        "elapsed_sec": round(elapsed_sec, 3),
        "tps": round(TOTAL_REQUESTS / elapsed_sec, 2) if elapsed_sec > 0 else 0.0,
        "status_counts": statuses,
        "http_200_rate_pct": round((count_200 / TOTAL_REQUESTS) * 100, 2),
        "error_count": errors,
        "latency_avg_ms": round(statistics.mean(latencies), 2) if latencies else 0.0,
        "latency_p50_ms": round(_percentile(latencies, 0.5), 2),
        "latency_p95_ms": round(_percentile(latencies, 0.95), 2),
        "latency_max_ms": round(max(latencies), 2) if latencies else 0.0,
    }


def _sample_metrics(stop_event: threading.Event, store: Dict[str, Any], pid: int) -> None:
    peak_rss = 0.0
    peak_depth = 0
    while not stop_event.is_set():
        peak_rss = max(peak_rss, _process_rss_mb(pid))
        try:
            data = _http_get_json(f"{BASE_URL}/metrics", timeout=1.0)
            queue = data.get("queue") or {}
            peak_depth = max(peak_depth, int(queue.get("depth", 0)))
        except Exception:
            pass
        time.sleep(0.25)
    store["peak_memory_rss_mb"] = round(peak_rss, 2)
    store["peak_queue_depth"] = peak_depth


def _run_mode(queue_enabled: bool) -> Dict[str, Any]:
    proc = _start_server(queue_enabled=queue_enabled)
    stop_event = threading.Event()
    sampled: Dict[str, Any] = {}
    sampler = threading.Thread(target=_sample_metrics, args=(stop_event, sampled, proc.pid), daemon=True)

    try:
        _wait_for_health()
        baseline_metrics = _fetch_metrics_with_retry(timeout_sec=5.0)
        sampler.start()
        load_summary = _run_load()
        final_metrics = _fetch_metrics_with_retry(timeout_sec=20.0)
    finally:
        stop_event.set()
        sampler.join(timeout=2.0)
        _stop_server(proc)

    return {
        "queue_enabled": queue_enabled,
        "load": load_summary,
        "metrics_baseline": baseline_metrics,
        "metrics_final": final_metrics,
        "metrics_peak": sampled,
    }


def main() -> None:
    before = _run_mode(queue_enabled=False)
    after = _run_mode(queue_enabled=True)
    report = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "base_url": BASE_URL,
        "total_requests": TOTAL_REQUESTS,
        "concurrency": CONCURRENCY,
        "before_queue_disabled": before,
        "after_queue_enabled": after,
    }
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
