"""Example endpoint tests."""


def test_example_endpoint(client):
    """Test example endpoint echoes message."""
    response = client.post(
        "/api/v1/example/",
        json={"message": "Hello, World!"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"
    assert data["echo"] == "Hello, World!"


def test_example_ping(client):
    """Test ping endpoint."""
    response = client.get("/api/v1/example/ping")
    assert response.status_code == 200
    assert response.json() == {"ping": "pong"}
