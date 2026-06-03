"""Tests for the anonymous feedback endpoint."""

import pytest
from fastapi.testclient import TestClient

import app.api.v1.endpoints.feedback as feedback
from app.main import app


@pytest.fixture(autouse=True)
def _fresh_limiter():
    """Reset the shared rate limiter's state between tests."""
    feedback._limiter._hits.clear()
    feedback._limiter._next_compaction_at = 0.0
    yield


def test_feedback_accepts_submission():
    resp = TestClient(app).post(
        "/api/v1/feedback/",
        json={"category": "bug", "message": "Something broke", "context": {"screen": "home"}},
    )
    assert resp.status_code == 201
    assert resp.json()["status"] == "received"
    assert resp.json()["id"]


def test_feedback_requires_message():
    resp = TestClient(app).post("/api/v1/feedback/", json={"category": "bug", "message": ""})
    assert resp.status_code == 422


def test_feedback_rate_limited_per_ip():
    client = TestClient(app)
    payloads = {"category": "bug", "message": "spam"}
    # Limiter allows 5 per window; the 6th is blocked.
    for _ in range(5):
        assert client.post("/api/v1/feedback/", json=payloads).status_code == 201
    blocked = client.post("/api/v1/feedback/", json=payloads)
    assert blocked.status_code == 429
    assert "Retry-After" in blocked.headers
