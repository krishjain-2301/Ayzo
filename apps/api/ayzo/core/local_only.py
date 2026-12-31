"""
Keeps web pages away from AYZO's local servers.

AYZO has no login and can start programs, and any page open in the user's
browser can send requests to 127.0.0.1. Two checks stop that:

- Host must be a loopback name. A page that points its own domain at 127.0.0.1
  (DNS rebinding) still sends its own domain here.
- Origin, which browsers add to every cross-site request that can read a reply
  or change something, must be AYZO's own dashboard or this server itself.

Programs such as curl and the command line send no Origin and are let through:
they already run on this machine.
"""

from urllib.parse import urlsplit

from starlette.responses import JSONResponse

from ayzo.services.safety import LOOPBACK_HOSTS

# Docker's name for this machine, used by an app in a container. No website can own it.
_LOCAL_NAMES = LOOPBACK_HOSTS | {"host.docker.internal"}


def _hostname(url: str) -> str:
    try:
        return (urlsplit(url).hostname or "").lower()
    except ValueError:
        return ""


class LocalOnlyMiddleware:
    """`origins`: the pages allowed to call this server. None allows any page served from this machine."""

    def __init__(self, app, origins: list[str] | None = None):
        self.app = app
        self.origins = origins

    def _refusal(self, headers: list[tuple[bytes, bytes]]) -> str | None:
        hosts = [v.decode("latin-1") for k, v in headers if k == b"host"]
        if len(hosts) != 1 or _hostname(f"//{hosts[0]}") not in _LOCAL_NAMES:
            return "AYZO only answers requests addressed to this machine (127.0.0.1 or localhost)."
        for origin in (v.decode("latin-1") for k, v in headers if k == b"origin"):
            if origin == f"http://{hosts[0]}":
                continue
            allowed = _hostname(origin) in LOOPBACK_HOSTS if self.origins is None else origin in self.origins
            if not allowed:
                return "This page is not allowed to use AYZO. If it is your own dashboard, add its address to CORS_ORIGINS."
        return None

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            refusal = self._refusal(scope["headers"])
            if refusal:
                await JSONResponse({"detail": refusal}, status_code=403)(scope, receive, send)
                return
        await self.app(scope, receive, send)
