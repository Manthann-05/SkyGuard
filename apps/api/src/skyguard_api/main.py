import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from skyguard_api.config import get_settings
from skyguard_api.logging import configure_logging
from skyguard_api.routers.demo import router as demo_router
from skyguard_api.routers.system import router as system_router
from skyguard_api.routers.telemetry import router as telemetry_router

logger = logging.getLogger(__name__)


async def _run_embedded_worker() -> None:
    try:
        from skyguard_worker.main import run_worker
    except ImportError:
        logger.warning("EMBEDDED_WORKER=true but skyguard_worker is not installed.")
        return
    try:
        await run_worker()
    except asyncio.CancelledError:
        raise
    except Exception:
        logger.exception("Embedded worker crashed; API remains available.")


@asynccontextmanager
async def _lifespan(_app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    worker_task: asyncio.Task[None] | None = None
    if settings.embedded_worker:
        logger.info("Starting embedded L0-L5 inference worker inside API process.")
        worker_task = asyncio.create_task(_run_embedded_worker())
    try:
        yield
    finally:
        if worker_task is not None:
            worker_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await worker_task


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)

    app = FastAPI(
        title="SkyGuard API",
        version="0.1.0",
        description="Real-time anomaly detection trust layer for Automatic Weather Stations.",
        lifespan=_lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_origin_regex=settings.cors_origin_regex or None,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def request_id_middleware(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        request_id = request.headers.get("X-Request-ID") or str(uuid4())
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        logger.info(
            "%s %s -> %s",
            request.method,
            request.url.path,
            response.status_code,
            extra={"request_id": request_id},
        )
        return response

    app.include_router(system_router)
    app.include_router(telemetry_router)
    app.include_router(demo_router)
    return app


app = create_app()
