"""Tests for the public health endpoint."""

from fastapi.testclient import TestClient

from myassistant.api.app import app


def test_health_endpoint_returns_minimal_status() -> None:
    client = TestClient(app)

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": "myassistantbot",
        "version": "0.1.0",
    }
