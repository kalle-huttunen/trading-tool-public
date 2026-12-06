"""CORS middleware allows the configured frontend origin to hit /health."""

from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from tradingtool.main import app


@pytest.mark.integration
async def test_health_responds_with_cors_header_for_frontend_origin() -> None:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get(
            "/health",
            headers={"Origin": "http://localhost:5193"},
        )
    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == "http://localhost:5193"
