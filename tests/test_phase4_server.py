"""
Phase 4 tests for L3 Thin Local HTTP Shell (lyrx_server).
"""

import httpx
from fastapi.testclient import TestClient

from lyrx import LyrxClient, LyrxSettings
from lyrx_server import create_app
from lyrx_server.cli import build_parser
from tests.fixtures.samples import SAMPLE_YRC_TEXT


def test_direct_id_fetch_endpoint_via_thin_shell(tmp_path):
    def handler(request: httpx.Request) -> httpx.Response:
        if "song/lyric/v1" in str(request.url):
            return httpx.Response(200, json={"code": 200, "yrc": {"lyric": SAMPLE_YRC_TEXT}})
        return httpx.Response(404)

    settings = LyrxSettings(cache_db_path=str(tmp_path / "api.db"))
    http_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    lyrx_client = LyrxClient(settings, http_client=http_client)
    app = create_app(settings, client=lyrx_client)

    with TestClient(app) as client:
        resp = client.post(
            "/api/v1/lyrics",
            json={
                "source": "Netease",
                "source_id": "32507038",
                "title": "演员",
                "artist": "薛之谦",
            },
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["ok"] is True
        assert body["message"] == "matched"
        assert body["match"]["source"] == "Netease"
        assert body["match"]["source_id"] == "32507038"
        assert len(body["lyrics"]["main"]) == 2

        # Unknown provider returns honest 400
        bad = client.post("/api/v1/lyrics", json={"source": "NoSuchSource", "source_id": "1"})
        assert bad.status_code == 400


def test_cli_defaults_to_localhost():
    args = build_parser().parse_args([])
    assert args.host == "127.0.0.1"
    assert args.port == 8000
    assert args.no_disk_cache is False
