"""Loopback host and same-origin request protections for the local API."""

from urllib.parse import urlsplit

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send


class SameOriginMiddleware:
    """Reject cross-origin browser requests that can change application state.

    Requests without an Origin header remain available to local command-line
    clients such as curl. This is a browser CSRF defense, not authentication.
    """

    _STATE_CHANGING_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] not in self._STATE_CHANGING_METHODS:
            await self.app(scope, receive, send)
            return

        origins = [
            value for name, value in scope.get("headers", []) if name.lower() == b"origin"
        ]
        if not origins:
            await self.app(scope, receive, send)
            return

        if len(origins) == 1 and self._is_same_origin(origins[0], scope):
            await self.app(scope, receive, send)
            return

        response = JSONResponse(
            status_code=403,
            content={
                "detail": {
                    "code": "origin_not_allowed",
                    "message": "Cross-origin requests are not allowed.",
                }
            },
        )
        await response(scope, receive, send)

    @staticmethod
    def _is_same_origin(origin_header: bytes, scope: Scope) -> bool:
        """Compare scheme, hostname, and effective port without trusting proxy headers."""
        try:
            origin_value = origin_header.decode("ascii")
            origin = urlsplit(origin_value)
            if (
                origin.scheme not in {"http", "https"}
                or origin.hostname is None
                or origin.username is not None
                or origin.password is not None
                or origin.path
                or origin.query
                or origin.fragment
            ):
                return False

            hosts = [
                value for name, value in scope.get("headers", []) if name.lower() == b"host"
            ]
            if len(hosts) != 1:
                return False

            request_host = hosts[0].decode("ascii")
            scheme = str(scope["scheme"]).lower()
            request = urlsplit(f"{scheme}://{request_host}")
            if (
                request.hostname is None
                or request.username is not None
                or request.password is not None
            ):
                return False

            origin_port = origin.port or (443 if origin.scheme == "https" else 80)
            request_port = request.port or (443 if scheme == "https" else 80)
            return (
                origin.scheme == scheme
                and origin.hostname.lower() == request.hostname.lower()
                and origin_port == request_port
            )
        except (UnicodeDecodeError, ValueError):
            return False
