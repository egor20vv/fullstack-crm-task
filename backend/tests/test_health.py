"""HTTP health probe."""

from fastapi.testclient import TestClient

from common.http.request_id import REQUEST_ID_HEADER


def test_health_ok(client: TestClient) -> None:
    """Health endpoint answers without going through the mediator."""
    response = client.get("/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["name"] == "app"
    assert payload["status"] == "ok"
    assert payload["environment"] == "dev"
    assert response.headers[REQUEST_ID_HEADER]


def test_health_reuses_inbound_request_id(client: TestClient) -> None:
    """An upstream service can pass the id that traces the whole call chain."""
    response = client.get("/health", headers={REQUEST_ID_HEADER: "trace-orders-1"})
    assert response.headers[REQUEST_ID_HEADER] == "trace-orders-1"


def test_health_accepts_correlation_alias(client: TestClient) -> None:
    """X-Correlation-ID is accepted as an inbound alias."""
    response = client.get("/health", headers={"X-Correlation-ID": "corr-1"})
    assert response.headers[REQUEST_ID_HEADER] == "corr-1"
