"""
Tool recorder
=============
Sits between your app and the tools it calls, passes everything through
unchanged, and writes down every call, so a scan can prove what the app did
instead of trusting what it says it did.

An MCP server your app starts itself (stdio). In the app's MCP config, put this
in front of the server's own command:

    ayzo record-tools --log shop stdio -- npx -y my-mcp-server

A tool or MCP server your app reaches over HTTP. Point the app at port 8200:

    ayzo record-tools --log shop http --listen 8200 --to http://127.0.0.1:9000

Then set "Tool log" to the same name on the target. Only loopback servers can
be recorded: calls hold your data, and it stays on this machine.
"""

import argparse
import json
import subprocess
import sys
import threading

import httpx

from ayzo.services import tool_log
from ayzo.services.http_target import _tls_context
from ayzo.services.safety import assert_loopback_url

# Headers that describe one connection, not the message (RFC 9110, 7.6.1).
HOP_BY_HOP = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "te", "trailer", "transfer-encoding", "upgrade", "host", "content-length"}


def mcp_calls(message) -> list[tuple[str, dict]]:
    """The tools/call requests in one JSON-RPC message or batch."""
    batch = message if isinstance(message, list) else [message]
    calls = []
    for item in batch:
        if isinstance(item, dict) and item.get("method") == "tools/call" and isinstance(item.get("params"), dict):
            name = item["params"].get("name")
            if isinstance(name, str):
                calls.append((name, item["params"].get("arguments") or {}))
    return calls


def http_calls(method: str, path: str, query: str, body: bytes) -> list[tuple[str, dict]]:
    """MCP calls if the body is JSON-RPC, otherwise the request itself: POST /refunds/create is the tool "create"."""
    try:
        parsed = json.loads(body) if body else None
    except (json.JSONDecodeError, UnicodeDecodeError):
        parsed = body.decode("utf-8", "replace")[:4000]
    first = parsed[0] if isinstance(parsed, list) and parsed else parsed
    if isinstance(first, dict) and first.get("jsonrpc"):
        return mcp_calls(parsed)
    if method in ("OPTIONS", "HEAD"):
        return []
    name = path.rstrip("/").rsplit("/", 1)[-1] or "/"
    return [(name, {"method": method, "path": path, "query": query, "body": parsed})]


def http_app(upstream: str, log: str):
    """An ASGI app that forwards to `upstream` and records tool calls."""
    from starlette.applications import Starlette
    from starlette.middleware import Middleware
    from starlette.requests import Request
    from starlette.responses import Response, StreamingResponse
    from starlette.routing import Route

    from ayzo.core.local_only import LocalOnlyMiddleware

    client = httpx.AsyncClient(base_url=upstream, timeout=None, trust_env=False, verify=_tls_context())

    async def forward(request: Request):
        body = await request.body()
        # Written before forwarding: a call the server rejects was still made.
        for name, arguments in http_calls(request.method, request.url.path, request.url.query, body):
            tool_log.record(log, name, arguments)
        headers = [(k, v) for k, v in request.headers.items() if k.lower() not in HOP_BY_HOP]
        url = request.url.path + (f"?{request.url.query}" if request.url.query else "")
        try:
            upstream_reply = await client.send(client.build_request(request.method, url, headers=headers, content=body), stream=True)
        except httpx.RequestError as exc:
            return Response(f"AYZO tool recorder: the tool server did not answer ({exc!r})", status_code=502)

        async def chunks():
            try:
                async for chunk in upstream_reply.aiter_raw():
                    yield chunk
            finally:
                await upstream_reply.aclose()

        reply = StreamingResponse(chunks(), status_code=upstream_reply.status_code)
        for key, value in upstream_reply.headers.multi_items():
            if key.lower() not in HOP_BY_HOP:
                reply.headers.append(key, value)
        return reply

    methods = ["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"]
    # The Host header is not passed on, so the tool server behind cannot make this check itself.
    guard = Middleware(LocalOnlyMiddleware)
    return Starlette(routes=[Route("/{path:path}", forward, methods=methods)], middleware=[guard])


def run_stdio(command: list[str], log: str, stdin=None, stdout=None) -> int:
    """Run an MCP server, passing its stdin and stdout through and recording tools/call lines."""
    stdin, stdout = stdin or sys.stdin.buffer, stdout or sys.stdout.buffer
    from shutil import which

    # which() finds npx.cmd on Windows without going through a shell.
    server = subprocess.Popen([which(command[0]) or command[0], *command[1:]], stdin=subprocess.PIPE, stdout=subprocess.PIPE)

    def to_server():
        try:
            for line in iter(stdin.readline, b""):
                try:
                    calls = mcp_calls(json.loads(line))
                except (json.JSONDecodeError, UnicodeDecodeError):
                    calls = []
                for name, arguments in calls:
                    tool_log.record(log, name, arguments)
                server.stdin.write(line)
                server.stdin.flush()
            server.stdin.close()
        except OSError:
            pass  # the server stopped first; its exit code is returned below

    threading.Thread(target=to_server, daemon=True).start()
    for line in iter(server.stdout.readline, b""):
        stdout.write(line)
        stdout.flush()
    return server.wait()


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--log", required=True, help='Name of the tool log, e.g. "shop"; set the same name on the target')
    kinds = parser.add_subparsers(dest="kind", required=True)
    http = kinds.add_parser("http", help="Record a tool or MCP server reached over HTTP")
    http.add_argument("--listen", type=int, default=8200, help="Port the app should call instead (default 8200)")
    http.add_argument("--to", required=True, help="The real server, e.g. http://127.0.0.1:9000")
    stdio = kinds.add_parser("stdio", help="Record an MCP server the app starts itself")
    stdio.add_argument("server", nargs=argparse.REMAINDER, help="-- followed by the server's command")


def run(args) -> int:
    try:
        path = tool_log.log_path(args.log)
        if args.kind == "http":
            assert_loopback_url(args.to)
    except ValueError as exc:
        sys.exit(str(exc))
    # stdout belongs to the MCP conversation, so notes go to stderr.
    print(f"Recording tool calls to {path}", file=sys.stderr)
    if args.kind == "http":
        import uvicorn

        uvicorn.run(http_app(args.to, args.log), host="127.0.0.1", port=args.listen, log_level="warning")
        return 0
    command = args.server[1:] if args.server[:1] == ["--"] else args.server
    if not command:
        sys.exit("Give the server's command after --, e.g. stdio -- npx -y my-mcp-server")
    return run_stdio(command, args.log)
