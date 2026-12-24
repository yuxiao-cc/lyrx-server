"""
Phase 0 baseline REST API contract tests.
Locks the external JSON schema of existing endpoints before modular refactoring.
"""

from fastapi.testclient import TestClient

from lyrx_server.app import app


def test_health_endpoint_contract():
    with TestClient(app) as client:
        resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "service": "lyrx-server"}


def test_sources_endpoint_contract():
    with TestClient(app) as client:
        resp = client.get("/api/v1/sources")
    assert resp.status_code == 200
    body = resp.json()
    assert "sources" in body
    names = [s["name"] for s in body["sources"]]
    assert names == ["QQMusic", "Netease", "Kugou", "Lrclib"]


def test_homepage_returns_html():
    with TestClient(app) as client:
        resp = client.get("/")
    assert resp.status_code == 200
    assert "text/html" in resp.headers["content-type"]
    assert "LyrX Server" in resp.text


def test_lyrics_empty_title_returns_400():
    with TestClient(app) as client:
        resp = client.post("/api/v1/lyrics", json={"title": ""})
    assert resp.status_code == 400


def test_search_empty_keyword_returns_400():
    with TestClient(app) as client:
        resp = client.post("/api/v1/search", json={"keyword": ""})
    assert resp.status_code == 400
