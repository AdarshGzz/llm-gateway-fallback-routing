import logging
import time
import uuid

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from prometheus_client import make_asgi_app

from app.api.chat import router as chat_router
from app.api.provider_health import router as health_router

from app.core.rate_limit_dependency import redis_client

from app.observability.json_formatter import JSONFormatter
from app.observability.metrics import (
    GATEWAY_REQUESTS,
    GATEWAY_REQUEST_DURATION,
)


# --------------------------------------------------
# Structured JSON logging
# --------------------------------------------------

console_handler = logging.StreamHandler()

console_handler.setFormatter(JSONFormatter())

app_logger = logging.getLogger("app")

app_logger.setLevel(logging.INFO)

if not app_logger.handlers:
    app_logger.addHandler(console_handler)

app_logger.propagate = False


# --------------------------------------------------
# Application lifespan
# --------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):

    # Application startup
    yield

    # Application shutdown
    await redis_client.aclose()


# --------------------------------------------------
# FastAPI application
# --------------------------------------------------

app = FastAPI(
    title="LLM Gateway",
    description="Multi-provider LLM Gateway with Fallback Routing",
    version="1.0.0",
    lifespan=lifespan,
)


# --------------------------------------------------
# Prometheus metrics endpoint
# --------------------------------------------------

app.mount(
    "/metrics",
    make_asgi_app()
)


# --------------------------------------------------
# API routers
# --------------------------------------------------

app.router.include_router(
    chat_router,
    prefix="/v1"
)

app.router.include_router(
    health_router,
    prefix="/v1"
)


# --------------------------------------------------
# Request ID and Prometheus metrics middleware
# --------------------------------------------------

@app.middleware("http")
async def request_id_middleware(
    request: Request,
    call_next
):

    request_id = str(uuid.uuid4())

    request.state.request_id = request_id

    start_time = time.perf_counter()

    # Exclude Prometheus scrapes from gateway metrics
    record_metrics = request.url.path not in (
        "/metrics",
        "/metrics/",
    )

    try:
        response = await call_next(request)

        # Preserve request ID response header
        response.headers["X-Request-ID"] = request_id

        if record_metrics:

            # Classify HTTP response outcome
            if response.status_code < 400:
                outcome = "success"

            elif response.status_code < 500:
                outcome = "client_error"

            else:
                outcome = "server_error"

            GATEWAY_REQUESTS.labels(
                outcome=outcome
            ).inc()

        return response

    except Exception:

        if record_metrics:

            GATEWAY_REQUESTS.labels(
                outcome="server_error"
            ).inc()

        raise

    finally:

        if record_metrics:

            elapsed = time.perf_counter() - start_time

            GATEWAY_REQUEST_DURATION.observe(
                elapsed
            )


# --------------------------------------------------
# Root endpoint
# --------------------------------------------------

@app.get("/")
async def root():

    return {
        "message": "Welcome to LLM Gateway",
        "status": "running",
    }


# --------------------------------------------------
# Basic health endpoint
# --------------------------------------------------

@app.get("/health")
async def health_check():

    return {
        "status": "healthy",
        "service": "llm-gateway",
    }