from pathlib import Path

from fastapi.testclient import TestClient

from app.main import create_app


def test_health_endpoint(client: TestClient) -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_root_returns_404_when_frontend_dist_missing(tmp_path: Path) -> None:
    missing_dist = tmp_path / "dist"
    test_app = create_app(frontend_dist_dir=missing_dist)
    test_client = TestClient(test_app)

    assert test_client.get("/").status_code == 404
    assert test_client.get("/api/health").json() == {"status": "ok"}


def test_frontend_dist_mounted_without_shadowing_api(tmp_path: Path) -> None:
    dist_dir = tmp_path / "dist"
    dist_dir.mkdir()
    (dist_dir / "index.html").write_text("<!doctype html><h1>TV Remote</h1>", encoding="utf-8")

    test_app = create_app(frontend_dist_dir=dist_dir)
    test_client = TestClient(test_app)

    root_response = test_client.get("/")
    assert root_response.status_code == 200
    assert "TV Remote" in root_response.text

    health_response = test_client.get("/api/health")
    assert health_response.status_code == 200
    assert health_response.json() == {"status": "ok"}

    unknown_api = test_client.get("/api/unknown")
    assert unknown_api.status_code == 404
    assert unknown_api.json() == {"detail": "Not Found"}

    # Ensure POST-only /api routes still return 405 instead of falling through to StaticFiles
    assert test_client.get("/api/system/suspend").status_code == 405
    assert test_client.get("/api/system/poweroff").status_code == 405

