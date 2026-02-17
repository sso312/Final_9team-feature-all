from __future__ import annotations

from fastapi.testclient import TestClient

import src.api.server as server_module
from src.api.server import MAX_ROWS, app


client = TestClient(app)


def test_visualize_rejects_large_rows() -> None:
    payload = {
        "user_query": "월별 추세",
        "sql": "SELECT * FROM sample",
        "rows": [{"x": i} for i in range(MAX_ROWS + 1)],
    }
    response = client.post("/visualize", json=payload)
    assert response.status_code == 413
    body = response.json()
    assert body["detail"]["code"] == "ROWS_LIMIT_EXCEEDED"


def test_visualize_can_defer_insight() -> None:
    payload = {
        "user_query": "Show trend",
        "sql": "SELECT month, value FROM sample",
        "include_insight": False,
        "rows": [
            {"month": "2024-01", "value": 1},
            {"month": "2024-02", "value": 2},
        ],
    }
    response = client.post("/visualize", json=payload, headers={"x-user-id": "test-user-a"})
    assert response.status_code == 200
    body = response.json()
    assert body["insight"] is None
    assert body["insight_status"] == "deferred"


def test_visualize_rate_limited() -> None:
    original_limit = server_module.RATE_LIMIT_PER_MIN
    original_queue_enabled = server_module.VIS_QUEUE_ENABLED
    try:
        server_module.VIS_QUEUE_ENABLED = False
        server_module.RATE_LIMIT_PER_MIN = 1
        server_module._RATE_BUCKETS.clear()
        payload = {
            "user_query": "Show trend",
            "sql": "SELECT month, value FROM sample",
            "include_insight": False,
            "rows": [
                {"month": "2024-01", "value": 1},
                {"month": "2024-02", "value": 2},
            ],
        }
        first = client.post("/visualize", json=payload, headers={"x-user-id": "rate-user"})
        second = client.post("/visualize", json=payload, headers={"x-user-id": "rate-user"})
        assert first.status_code == 200
        assert second.status_code == 429
        assert second.json()["detail"]["code"] == "RATE_LIMITED"
    finally:
        server_module.VIS_QUEUE_ENABLED = original_queue_enabled
        server_module.RATE_LIMIT_PER_MIN = original_limit
        server_module._RATE_BUCKETS.clear()

