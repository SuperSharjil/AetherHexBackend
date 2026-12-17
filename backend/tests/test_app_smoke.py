from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_check():
    response = client.get("/")

    assert response.status_code == 200
    assert response.json()["status"].startswith("Aether Hex")


def test_static_test_client_is_served():
    response = client.get("/static/test_client.html")

    assert response.status_code == 200
    assert "Aether Hex" in response.text
