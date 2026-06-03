"""Reject HTTP requests whose body exceeds a size cap.

Enforced on two paths so a chunked body can't bypass the cap by omitting
``Content-Length``:

1. Fast path — reject before reading any body when ``Content-Length`` is over
   the cap.
2. Streamed path — wrap ASGI ``receive`` and count bytes as they arrive.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from starlette.types import ASGIApp, Message, Receive, Scope, Send

# 10 MB — generous for image uploads, tight enough to deter trivial DoS.
MAX_REQUEST_BODY_SIZE = 10 * 1024 * 1024

_OVERSIZED_BODY = b'{"detail":"Request body too large."}'


class RequestSizeLimitMiddleware:
    """Reject HTTP requests whose body exceeds ``max_body_size`` bytes (413)."""

    def __init__(self, app: ASGIApp, max_body_size: int = MAX_REQUEST_BODY_SIZE) -> None:
        self.app = app
        self.max_body_size = max_body_size

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        for name, value in scope.get("headers") or ():
            if name == b"content-length":
                try:
                    declared = int(value)
                except ValueError:
                    break
                if declared > self.max_body_size:
                    await _send_413(send)
                    return
                break

        # Streamed path: count bytes as they arrive. We cannot rely on raising an
        # exception out of the app — Starlette's inner error middleware would turn
        # it into a 500 (response already started) before our outer handler could
        # send a 413. Instead, on exceed we (a) tell the app the request ended via
        # http.disconnect so it stops/cleans up, and (b) suppress whatever the app
        # then tries to send and emit exactly one 413 ourselves.
        total = 0
        exceeded = False
        sent_413 = False

        async def limited_receive() -> Message:
            nonlocal total, exceeded
            if exceeded:
                # The body is already over the cap; signal end-of-request so the
                # app unwinds instead of awaiting more chunks.
                return {"type": "http.disconnect"}
            message = await receive()
            if message["type"] == "http.request":
                total += len(message.get("body", b""))
                if total > self.max_body_size:
                    exceeded = True
                    return {"type": "http.disconnect"}
            return message

        async def tracking_send(message: Message) -> None:
            nonlocal sent_413
            if exceeded:
                # Swallow the app's response and emit our 413 exactly once.
                if not sent_413:
                    sent_413 = True
                    await _send_413(send)
                return
            await send(message)

        await self.app(scope, limited_receive, tracking_send)

        # If the app finished without ever sending a response (e.g. it propagated
        # the disconnect without producing output), still emit the 413.
        if exceeded and not sent_413:
            sent_413 = True
            await _send_413(send)


async def _send_413(send: Callable[[Message], Awaitable[None]]) -> None:
    await send(
        {
            "type": "http.response.start",
            "status": 413,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(_OVERSIZED_BODY)).encode()),
            ],
        }
    )
    await send({"type": "http.response.body", "body": _OVERSIZED_BODY})
