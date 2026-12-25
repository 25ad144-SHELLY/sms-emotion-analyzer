"""Refuses requests before their body is parsed: unknown Host headers and bodies that are too large."""

from __future__ import annotations

from typing import Any

from backend.app.config import MAX_BATCH, MAX_TEXT_CHARS

# The largest valid batch. JSON may write one character as 12 bytes, such as "\ud83d\ude2d" for an emoji.
MAX_BODY_BYTES = MAX_BATCH * (MAX_TEXT_CHARS * 12 + 10) + 1000


def host_name(header: str) -> str:
    """The host without its port: "localhost:8000" gives "localhost" and "[::1]:8000" gives "[::1]"."""
    name, colon, port = header.strip().lower().rpartition(":")
    return name if colon and port.isdigit() else header.strip().lower()


class RequestGuard:
    """Checking Host stops a website from reaching this local server through a domain it controls (DNS rebinding)."""

    def __init__(self, app: Any, allowed_hosts: tuple[str, ...], error: Any) -> None:
        self.app, self.allowed_hosts, self.error = app, allowed_hosts, error

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = dict(scope["headers"])
        if host_name(headers.get(b"host", b"").decode("latin-1")) not in self.allowed_hosts:
            return await self.error(400, "invalid_host", "This host name is not allowed.")(scope, receive, send)

        too_large = self.error(413, "too_large", f"The body is larger than {MAX_BODY_BYTES} bytes.")
        length = headers.get(b"content-length", b"")
        if length.isdigit() and int(length) > MAX_BODY_BYTES:
            return await too_large(scope, receive, send)
        # The header can be missing, so count what really arrives, then hand it on.
        body, more = b"", True
        while more:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            body += message.get("body", b"")
            more = message.get("more_body", False)
            if len(body) > MAX_BODY_BYTES:
                return await too_large(scope, receive, send)
        waiting = [{"type": "http.request", "body": body, "more_body": False}]

        async def replay() -> Any:
            return waiting.pop() if waiting else await receive()

        await self.app(scope, replay, send)
