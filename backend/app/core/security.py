"""Request-boundary security: bearer token, origin check, body cap, headers.

The desktop shell generates a per-launch token and passes it as ``API_TOKEN``;
the renderer receives the same value through the isolated preload bridge. A
hosted deployment must configure ``API_TOKEN`` itself. When a token is
configured, every request must carry it (``Authorization: Bearer`` or the
``?token=`` query used by SSE and other header-less clients). Only when no
token is configured are tokenless loopback requests (or the in-process test
client) accepted, which keeps the local developer workflow usable without
weakening a network-exposed install.
"""

from __future__ import annotations

import hmac
import ipaddress
from urllib.parse import parse_qs

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.config import settings

_MUTATING = frozenset({"POST", "PUT", "PATCH", "DELETE"})
_LOOPBACK = frozenset({"127.0.0.1", "::1", "localhost"})
_PUBLIC_PATHS = frozenset({"/health", "/docs", "/redoc", "/openapi.json"})


def _required_scope(method: str, path: str) -> str:
    if path.endswith("/download") or path.startswith("/api/v1/export"):
        return "export"
    if path.startswith("/api/v1/keys"):
        return "admin"
    if method in _MUTATING:
        if "/generations" in path or "/batches" in path:
            return "generate"
        return "admin"
    return "read"


def _header(headers: list[tuple[bytes, bytes]], name: str) -> str | None:
    target = name.lower().encode()
    for key, value in headers:
        if key.lower() == target:
            return value.decode("latin-1")
    return None


class _BodyTooLarge(Exception):
    pass


class SecurityMiddleware:
    """Pure ASGI middleware so SSE responses are never buffered."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    @property
    def token(self) -> str | None:
        return settings.api_token

    @property
    def max_json_body_bytes(self) -> int:
        return settings.max_json_body_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        method = scope.get("method", "GET").upper()
        headers = scope.get("headers", [])
        client_host = (scope.get("client") or ("", 0))[0]
        query = scope.get("query_string", b"").decode("latin-1")
        is_api = path.startswith("/api/v1")

        if (
            is_api
            and method != "OPTIONS"  # CORS preflight carries no credential
            and path not in _PUBLIC_PATHS
            and not await self._authorized(headers, query, client_host, method, path)
        ):
            await self._respond(
                scope,
                send,
                JSONResponse(
                    {"detail": "Missing or invalid API token"},
                    status_code=401,
                    headers={"WWW-Authenticate": "Bearer"},
                ),
            )
            return

        if is_api and method in _MUTATING and not await self._origin_allowed(
            headers, client_host, method, path
        ):
            await self._respond(
                scope, send, JSONResponse({"detail": "Cross-origin mutation rejected"}, status_code=403)
            )
            return

        if is_api and "json" in (_header(headers, "content-type") or ""):
            declared = _header(headers, "content-length")
            if declared and declared.isdigit() and int(declared) > self.max_json_body_bytes:
                await self._respond(
                    scope,
                    send,
                    JSONResponse(
                        {"detail": "Request body exceeds the configured JSON limit"},
                        status_code=413,
                    ),
                )
                return
            receive = self._limited_receive(receive, self.max_json_body_bytes)

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                response_headers = list(message.get("headers", []))
                for name, value in (
                    (b"x-content-type-options", b"nosniff"),
                    (b"referrer-policy", b"no-referrer"),
                    (b"x-frame-options", b"DENY"),
                ):
                    if not any(key.lower() == name for key, _ in response_headers):
                        response_headers.append((name, value))
                message = {**message, "headers": response_headers}
            await send(message)

        try:
            await self.app(scope, receive, send_with_headers)
        except _BodyTooLarge:
            await self._respond(
                scope,
                send,
                JSONResponse({"detail": "Request body exceeds the configured JSON limit"}, status_code=413),
            )

    async def _authorized(
        self,
        headers: list[tuple[bytes, bytes]],
        query: str,
        client_host: str,
        method: str = "",
        path: str = "",
    ) -> bool:
        supplied = _header(headers, "authorization") or ""
        bearer = supplied[7:].strip() if supplied.lower().startswith("bearer ") else ""
        # URLSearchParams percent-encodes reserved characters in environment
        # supplied tokens, so decode the SSE query value before comparing it.
        query_token = parse_qs(query, keep_blank_values=True).get("token", [""])[0]
        candidate = bearer or query_token

        if self.token and candidate and hmac.compare_digest(candidate, self.token):
            return True
        if candidate:
            from app.db import repository as repo

            record = await repo.get_api_key_by_token(candidate)
            if record is None:
                return False
            scopes = set(record.get("scopes") or [])
            required = _required_scope(method, path)
            if "admin" not in scopes and required not in scopes:
                return False
            await repo.touch_api_key(record["id"])
            return True
        if self.token:
            return False
        if client_host in _LOOPBACK:
            return True
        if settings.trust_test_client and client_host == "testclient":
            return True
        if settings.trust_proxy:
            try:
                return ipaddress.ip_address(client_host).is_private
            except ValueError:
                return False
        return False

    async def _origin_allowed(
        self,
        headers: list[tuple[bytes, bytes]],
        client_host: str,
        method: str = "",
        path: str = "",
    ) -> bool:
        origin = _header(headers, "origin")
        if not origin:
            return True
        if origin in settings.allowed_origins:
            return True
        if (_header(headers, "sec-fetch-site") or "").lower() in {"same-origin", "none"}:
            return True
        return await self._authorized(headers, "", client_host, method, path)

    def _limited_receive(self, receive: Receive, limit: int) -> Receive:
        total = 0

        async def wrapped() -> Message:
            nonlocal total
            message = await receive()
            if message["type"] == "http.request":
                total += len(message.get("body", b""))
                if total > limit:
                    raise _BodyTooLarge()
            return message

        return wrapped

    @staticmethod
    async def _respond(scope: Scope, send: Send, response: JSONResponse) -> None:
        async def no_receive() -> Message:
            return {"type": "http.request", "body": b"", "more_body": False}

        async def secured_send(message: Message) -> None:
            if message["type"] == "http.response.start":
                response_headers = list(message.get("headers", []))
                for name, value in (
                    (b"x-content-type-options", b"nosniff"),
                    (b"referrer-policy", b"no-referrer"),
                    (b"x-frame-options", b"DENY"),
                ):
                    if not any(key.lower() == name for key, _ in response_headers):
                        response_headers.append((name, value))
                message = {**message, "headers": response_headers}
            await send(message)

        await response(scope, no_receive, secured_send)
