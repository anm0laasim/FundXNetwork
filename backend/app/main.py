import logging
import traceback
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from .config import settings
from .db import bootstrap, close_client, get_client
from .rate_limit import RateLimitMiddleware
from .routers import account_security, admin, auth, client, public
from .utils import utcnow

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("fundx")


def _error(status_code: int, code: str, message: str, fields: dict[str, str] | None = None) -> JSONResponse:
    return JSONResponse(status_code=status_code, content={"detail": {"code": code, "message": message, "fields": fields or {}}})


@asynccontextmanager
async def lifespan(app: FastAPI):
    bootstrap()
    yield
    close_client()


def create_app() -> FastAPI:
    app = FastAPI(
        title="FundX Network API",
        version="1.0.0",
        description="Backend API for the FundX Network participation platform.",
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )

    app.add_middleware(RateLimitMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(RequestValidationError)
    async def validation_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
        fields: dict[str, str] = {}
        for err in exc.errors():
            loc = [str(part) for part in err.get("loc", []) if part not in ("body", "query", "path")]
            key = loc[-1] if loc else "form"
            fields[key] = err.get("msg", "Invalid value")
        first = next(iter(fields.values()), "Please check the highlighted fields.")
        return _error(422, "VALIDATION_ERROR", first if len(fields) == 1 else "Please check the highlighted fields.", fields)

    @app.exception_handler(StarletteHTTPException)
    async def http_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        detail = exc.detail
        if isinstance(detail, dict) and "code" in detail:
            return JSONResponse(
                status_code=exc.status_code,
                content={"detail": {"code": detail.get("code", "ERROR"), "message": detail.get("message", "Request failed."), "fields": detail.get("fields", {})}},
                headers=getattr(exc, "headers", None),
            )
        message = str(detail) if detail else "Request failed."
        code = "NOT_FOUND" if exc.status_code == 404 else "HTTP_ERROR"
        return _error(exc.status_code, code, message)

    @app.exception_handler(Exception)
    async def unhandled_handler(request: Request, exc: Exception) -> JSONResponse:
        log.error("Unhandled error on %s %s: %s\n%s", request.method, request.url.path, exc, traceback.format_exc())
        return _error(500, "INTERNAL_ERROR", "Something went wrong on our side. Please try again.")

    @app.get("/api/health", tags=["health"])
    def health() -> dict:
        get_client().admin.command("ping")
        return {"status": "ok", "database": "connected", "time": utcnow(), "environment": "production" if settings.frontend_url.startswith("https://") else "development"}

    app.include_router(auth.router, prefix="/api")
    app.include_router(account_security.router, prefix="/api")
    app.include_router(public.router, prefix="/api")
    app.include_router(client.router, prefix="/api")
    app.include_router(admin.router, prefix="/api")
    return app


app = create_app()
