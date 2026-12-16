"""Loopback host, same-origin, and request-size protections for the local API."""

import secrets
from urllib.parse import urlsplit

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send


TAURI_APP_ORIGINS = (
    "tauri://localhost",
    "http://tauri.localhost",
    "http://127.0.0.1:5173",
)


class SameOriginMiddleware:
    """Reject cross-origin browser requests that can change application state.

    Requests without an Origin header remain available to local command-line
    clients such as curl. This is a browser CSRF defense, not authentication.
    """

    _STATE_CHANGING_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})

    def __init__(self, app: ASGIApp, *, allow_tauri_origin: bool = False) -> None:
        self.app = app
        self.allow_tauri_origin = allow_tauri_origin

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] not in self._STATE_CHANGING_METHODS:
            await self.app(scope, receive, send)
            return

        origins = [value for name, value in scope.get("headers", []) if name.lower() == b"origin"]
        if not origins:
            await self.app(scope, receive, send)
            return

        tauri_origin_allowed = False
        if self.allow_tauri_origin and len(origins) == 1:
            try:
                tauri_origin_allowed = origins[0].decode("ascii") in TAURI_APP_ORIGINS
            except UnicodeDecodeError:
                tauri_origin_allowed = False

        if len(origins) == 1 and (
            self._is_same_origin(origins[0], scope) or tauri_origin_allowed
        ):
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

            hosts = [value for name, value in scope.get("headers", []) if name.lower() == b"host"]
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


class RequestBodySizeLimitMiddleware:
    """Reject HTTP request bodies larger than the configured byte limit."""

    def __init__(self, app: ASGIApp, *, max_body_bytes: int) -> None:
        self.app = app
        self.max_body_bytes = max_body_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        content_lengths = [
            value for name, value in scope.get("headers", []) if name.lower() == b"content-length"
        ]
        if len(content_lengths) > 1:
            await self._reject(scope, receive, send, 400, "invalid_content_length")
            return

        if content_lengths:
            try:
                declared_length = content_lengths[0].decode("ascii")
                if not declared_length.isdecimal():
                    raise ValueError
            except (UnicodeDecodeError, ValueError):
                await self._reject(scope, receive, send, 400, "invalid_content_length")
                return

            if int(declared_length) > self.max_body_bytes:
                await self._reject(scope, receive, send, 413, "request_body_too_large")
                return

        body = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            if message["type"] != "http.request":
                continue

            body.extend(message.get("body", b""))
            if len(body) > self.max_body_bytes:
                await self._reject(scope, receive, send, 413, "request_body_too_large")
                return

            if not message.get("more_body", False):
                break

        buffered_body = bytes(body)
        body_sent = False

        async def replay_receive() -> Message:
            nonlocal body_sent
            if not body_sent:
                body_sent = True
                return {
                    "type": "http.request",
                    "body": buffered_body,
                    "more_body": False,
                }
            return await receive()

        await self.app(scope, replay_receive, send)

    async def _reject(
        self,
        scope: Scope,
        receive: Receive,
        send: Send,
        status_code: int,
        code: str,
    ) -> None:
        message = (
            "Request body exceeds the configured size limit."
            if status_code == 413
            else "The Content-Length header is invalid."
        )
        response = JSONResponse(
            status_code=status_code,
            content={"detail": {"code": code, "message": message}},
        )
        await response(scope, receive, send)


class ApiTokenMiddleware:
    """Require a bearer token for every versioned API route."""

    def __init__(self, app: ASGIApp, *, token: str | None) -> None:
        self.app = app
        self.expected_token = token.encode("utf-8") if token is not None else None

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        path = scope.get("path", "")
        protected_path = path == "/api/v1" or path.startswith("/api/v1/")
        if scope["type"] != "http" or not protected_path or self.expected_token is None:
            await self.app(scope, receive, send)
            return

        credentials = [
            value for name, value in scope.get("headers", []) if name.lower() == b"authorization"
        ]
        authorized = False
        if len(credentials) == 1:
            scheme, separator, supplied_token = credentials[0].partition(b" ")
            authorized = (
                scheme.lower() == b"bearer"
                and bool(separator)
                and secrets.compare_digest(supplied_token, self.expected_token)
            )

        if authorized:
            await self.app(scope, receive, send)
            return

        response = JSONResponse(
            status_code=401,
            content={
                "detail": {
                    "code": "authentication_required",
                    "message": "A valid local API bearer token is required.",
                }
            },
            headers={"WWW-Authenticate": "Bearer"},
        )
        await response(scope, receive, send)
