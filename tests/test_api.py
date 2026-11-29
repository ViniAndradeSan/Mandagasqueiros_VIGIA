from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def test_health_check():
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "vigia-api"}
    assert response.headers["content-type"].startswith("application/json")


def test_openapi_contract():
    response = client.get("/openapi.json")
    assert response.status_code == 200
    schema = response.json()
    assert schema["info"]["version"] == "0.4.0"
    assert "get" in schema["paths"]["/api/v1/health"]


def test_swagger_available():
    response = client.get("/docs")
    assert response.status_code == 200
    assert "Swagger UI" in response.text


def test_unknown_route():
    assert client.get("/api/v1/unknown").status_code == 404


def test_unsupported_method():
    assert client.post("/api/v1/health").status_code == 405
