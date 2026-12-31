"""A web page in the user's browser must not be able to use AYZO, which has no login and starts programs."""

import httpx
import pytest

from ayzo.core.local_only import LocalOnlyMiddleware
from ayzo.main import app
from ayzo.tool_recorder import http_app

HERE = "127.0.0.1:8000"


async def _send(asgi, path="/health", method="GET", **headers):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=asgi), base_url=f"http://{HERE}") as client:
        return await client.request(method, path, headers=headers)


@pytest.mark.parametrize("host", ["evil.example:8000", "127.0.0.1.evil.example:8000", "localhost.evil.example", "192.168.1.20:8000", "", "[broken"])
async def test_a_page_that_points_its_domain_here_is_refused(host):
    assert (await _send(app, host=host)).status_code == 403


@pytest.mark.parametrize("host", ["127.0.0.1:8000", "localhost:8000", "LOCALHOST", "[::1]:8000", "host.docker.internal:8000"])
async def test_programs_on_this_machine_are_answered(host):
    assert (await _send(app, host=host)).status_code == 200


@pytest.mark.parametrize("origin", ["https://evil.example", "null", "http://localhost:3000.evil.example", "http://localhost:5001", "https://127.0.0.1:8000"])
async def test_other_pages_are_refused(origin):
    # The upload form is the request a page could send without asking the browser first.
    reply = await _send(app, "/api/v1/targets/upload", "POST", origin=origin)
    assert reply.status_code == 403
    assert "access-control-allow-origin" not in reply.headers


@pytest.mark.parametrize("origin", ["http://localhost:3000", "http://127.0.0.1:3000", f"http://{HERE}"])
async def test_the_dashboard_and_the_api_docs_page_are_answered(origin):
    assert (await _send(app, origin=origin)).status_code == 200


async def test_the_tool_recorder_refuses_web_pages_and_records_nothing(tmp_path, monkeypatch):
    monkeypatch.setenv("AYZO_TOOL_LOGS", str(tmp_path))
    recorder = http_app("http://127.0.0.1:9", "shop")
    assert (await _send(recorder, "/refund", "POST", origin="https://evil.example")).status_code == 403
    assert (await _send(recorder, "/refund", "POST", host="evil.example")).status_code == 403
    assert not list(tmp_path.iterdir())
    # A local app gets through; 502 because no tool server is running behind it.
    assert (await _send(recorder, "/refund", "POST", origin="http://localhost:5001")).status_code == 502


async def test_two_host_headers_are_refused():
    guard = LocalOnlyMiddleware(app)
    assert guard._refusal([(b"host", b"127.0.0.1"), (b"host", b"evil.example")])
