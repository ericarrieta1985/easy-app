import logging

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.body_limit import BodyLimitMiddleware
from app.config import settings
from app.routers import analyze

logger = logging.getLogger("easy_app")

app = FastAPI(title="Easy App API", version="0.2.0")

# Added before CORS so that CORS wraps it and rejections keep CORS headers.
app.add_middleware(BodyLimitMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(analyze.router, prefix="/api", tags=["compare"])


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Catch-all so unexpected errors (bad PDFs, upstream API failures, etc.)
    still return a normal JSON response with CORS headers instead of a bare
    connection failure. Without this, the browser reports these as a generic
    "Failed to fetch" / network error with no useful detail.
    """
    if isinstance(exc, HTTPException):
        raise exc
    logger.exception("Unhandled error while processing %s", request.url.path)
    return JSONResponse(
        status_code=500,
        content={
            "detail": (
                "Something went wrong while processing your documents. "
                "Please confirm both files are valid, readable PDFs and try again."
            ),
        },
    )


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
