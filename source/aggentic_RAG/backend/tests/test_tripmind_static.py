"""SPA deep links must not turn unknown API or asset paths into successful HTML."""
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient


@pytest.mark.parametrize("path,status", [
    ("/tripmind", 200),
    ("/sessions", 200),
    ("/api", 404),
    ("/api/nonexistent", 404),
    ("/docs/nonexistent", 404),
    ("/redoc/nonexistent", 404),
    ("/missing.js", 404),
])
def test_spa_deep_links_preserve_namespace_errors(tmp_path, path, status):
    from app.main import SPAStaticFiles
    (tmp_path / "index.html").write_text("<html>TripMind</html>", encoding="utf-8")
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.mount("/", SPAStaticFiles(directory=str(tmp_path), html=True))
    with TestClient(app) as client:
        response = client.get(path)
        assert response.status_code == status
        if status == 200:
            assert "TripMind" in response.text
        else:
            assert response.json() == {"detail": "Not Found"}
