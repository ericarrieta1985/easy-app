"""Reject oversized requests before the whole upload is received and stored."""

from __future__ import annotations

from fastapi import HTTPException
from starlette.responses import JSONResponse

from app.services.upload_checks import max_upload_bytes

# Room for multipart boundaries and headers around the two files.
_OVERHEAD_BYTES = 1024 * 1024


class BodyLimitMiddleware:
    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        limit = 2 * max_upload_bytes() + _OVERHEAD_BYTES
        detail = "The upload is too large. Check the size limit for each PDF."
        declared = dict(scope["headers"]).get(b"content-length", b"")
        if declared.isdigit() and int(declared) > limit:
            await JSONResponse({"detail": detail}, status_code=413)(scope, receive, send)
            return

        received = 0

        async def limited_receive():
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    raise HTTPException(status_code=413, detail=detail)
            return message

        await self.app(scope, limited_receive, send)
