from fastapi.testclient import TestClient
from app.main import app


client = TestClient(app)


def test_health_endpoint() -> None:
    """Verify the health endpoint returns 200 OK and expected payload."""
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["app"] == "Post-Visit Bot"
