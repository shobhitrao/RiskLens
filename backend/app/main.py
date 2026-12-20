"""RiskLens FastAPI application entrypoint."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.router import api_router
from app.api.routes import stream as stream_routes
from app.core.config import get_settings
from app.core.database import Base, SessionLocal, engine
from app.core.logging import configure_logging
from app.services.seed import seed_database
from app.services.simulator import live_controller

cfg = get_settings()
configure_logging(cfg.log_level)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    logger.info("Starting %s (%s)...", cfg.app_name, cfg.app_env)
    # Create tables automatically on SQLite dev/test; Postgres runs `alembic upgrade head`.
    if cfg.is_sqlite:
        Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_database(db)
    finally:
        db.close()
    yield
    await live_controller.stop()
    logger.info("Shutting down %s.", cfg.app_name)


_is_prod = cfg.app_env.lower() == "production"

app = FastAPI(
    title="RiskLens Fraud Detection API",
    description=(
        "Industry-oriented AI-powered transaction fraud monitoring platform combining "
        "PaySim-trained ML models (Logistic Regression, Random Forest, XGBoost), "
        "SHAP explainability, configurable rule-based scoring, JWT RBAC, and WebSocket live streaming. "
        "Simulated transactions are explicitly tagged with `is_simulated: true`."
    ),
    version="1.0.0",
    docs_url=None if _is_prod else "/docs",
    redoc_url=None if _is_prod else "/redoc",
    openapi_url=None if _is_prod else "/openapi.json",
    lifespan=lifespan,
)


@app.middleware("http")
async def security_headers_middleware(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
    response.headers["Cache-Control"] = "no-store"
    if _is_prod:
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return response


app.add_middleware(
    CORSMiddleware,
    allow_origins=cfg.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Accept"],
)


@app.exception_handler(RequestValidationError)
async def validation_error_handler(_request: Request, exc: RequestValidationError) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        content={"detail": "Validation failed", "errors": exc.errors()},
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(_request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled server error: %s", exc)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "An internal server error occurred"},
    )


# Mount REST v1 API
app.include_router(api_router, prefix=cfg.api_v1_prefix)

# Mount WebSocket endpoint at root `/ws/live` (and also available under `/api/v1/ws/live`)
app.add_api_websocket_route("/ws/live", stream_routes.websocket_live)


@app.get("/", tags=["Root"])
def root() -> dict:
    return {
        "service": cfg.app_name,
        "docs": "/docs",
        "health": f"{cfg.api_v1_prefix}/health",
        "websocket": "/ws/live",
    }
