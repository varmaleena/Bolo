"""Unit tests for the Phase 0 FastAPI gateway health check."""

from gateway.main import app, healthz


def test_gateway_healthz():
    route_paths = {getattr(route, "path", None) for route in app.routes}
    assert "/healthz" in route_paths
    result = healthz()
    assert result == {"status": "ok", "service": "bolo-gateway"}
