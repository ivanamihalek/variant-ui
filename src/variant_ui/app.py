"""The web application: API routes, error responses, security headers and the built user interface."""

import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator, Dict

from anyio.to_thread import current_default_thread_limiter
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from starlette.datastructures import MutableHeaders
from starlette.middleware.gzip import GZipMiddleware
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from variant_ui.api import METHODS, make_router
from variant_ui.catalog import CatalogError
from variant_ui.config import Settings
from variant_ui.gene_models import GeneModels
from variant_ui.neighborhood import NeighborhoodSource, NoNeighborhood
from variant_ui.query_pool import SMALL_ROW_COUNT, QueryPool
from variant_ui.store import CATALOG_INTERVAL, IndexUnavailableError, NotFoundError, Store
from variant_ui.views import BusyError, ViewCache, ViewError

logger = logging.getLogger(__name__)

CONTENT_POLICY = ("default-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'; "
                  "frame-ancestors 'none'")
DEFAULT_HEADERS: Dict[str, str] = {
    "Content-Security-Policy": CONTENT_POLICY, "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer",
    # browsers may store a response, but have to ask whether it is still valid
    "Cache-Control": "private, no-cache"}
# Vite puts a hash of the content into the names of the files in this directory
ASSET_PREFIX = "assets/"
ASSET_HEADERS: Dict[str, str] = {"Cache-Control": "public, max-age=31536000, immutable"}
MIN_COMPRESSED_BYTES = 1000
COMPRESSION_LEVEL = 5
# each request holds a thread until it is answered, and searches must leave some of them free for ordinary pages
SERVER_THREADS = 40
FREE_THREADS = 16


class ReadOnlyMiddleware:
    """Refuses everything but GET and HEAD, and adds the default headers to all responses."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                for name, value in DEFAULT_HEADERS.items():
                    headers.setdefault(name, value)
            await send(message)

        if scope["method"] in METHODS:
            await self.app(scope, receive, send_with_headers)
            return
        content = {"detail": "This server is read-only."}
        allow = {"Allow": ", ".join(METHODS)}
        await JSONResponse(content, 405, allow)(scope, receive, send_with_headers)


def _error_response(status: int, detail: str) -> JSONResponse:
    content = {"detail": detail}
    return JSONResponse(content, status)


def _add_error_handlers(app: FastAPI) -> None:
    """Every error has the form {"detail": "text for the user"}."""

    @app.exception_handler(NotFoundError)
    async def not_found(request: Request, error: NotFoundError) -> Response:
        return _error_response(404, str(error))

    @app.exception_handler(IndexUnavailableError)
    async def index_unavailable(request: Request, error: IndexUnavailableError) -> Response:
        return _error_response(409, str(error))

    @app.exception_handler(ViewError)
    async def bad_view(request: Request, error: ViewError) -> Response:
        return _error_response(422, str(error))

    @app.exception_handler(RequestValidationError)
    async def bad_parameters(request: Request, error: RequestValidationError) -> Response:
        # the location is ("query", name) or ("path", name), followed by an index for lists
        problems = [f"{'.'.join(str(part) for part in problem['loc'][1:])}: {problem['msg']}"
                    for problem in error.errors()]
        return _error_response(422, "; ".join(problems))

    @app.exception_handler(BusyError)
    async def busy(request: Request, error: BusyError) -> Response:
        response = _error_response(503, str(error))
        response.headers["Retry-After"] = "5"
        return response

    @app.exception_handler(CatalogError)
    async def no_catalog(request: Request, error: CatalogError) -> Response:
        # the message has the path of the directory, which is for the log only
        logger.error(str(error))
        return _error_response(503, "The server cannot read its dataset directory. Tell your instructor.")

    @app.exception_handler(Exception)
    async def unexpected(request: Request, error: Exception) -> Response:
        # sent from outside all middleware, so the headers have to be added here
        content = {"detail": "Internal server error"}
        return JSONResponse(content, 500, DEFAULT_HEADERS)


def _add_ui(app: FastAPI, ui_dir: Path) -> None:
    """Serve the built UI. Its files are listed once, so that no path is ever made from a request."""
    index_page = ui_dir / "index.html"
    if not index_page.is_file():
        message = f"no user interface in {ui_dir}, serving only the API"
        logger.info(message)
        return
    files = {path.relative_to(ui_dir).as_posix(): path for path in ui_dir.rglob("*") if path.is_file()}

    @app.api_route("/{name:path}", methods=METHODS, include_in_schema=False)
    def ui_file(name: str) -> FileResponse:
        if name == "api" or name.startswith("api/"):
            raise HTTPException(404)
        is_asset = name in files and name.startswith(ASSET_PREFIX)
        return FileResponse(files.get(name, index_page), headers=ASSET_HEADERS if is_asset else None)


def create_app(settings: Settings, catalog_interval: float = CATALOG_INTERVAL,
               small_row_count: int = SMALL_ROW_COUNT,
               neighborhood: NeighborhoodSource = NoNeighborhood()) -> FastAPI:
    pool = QueryPool(settings.max_queries, small_row_count)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        current_default_thread_limiter().total_tokens = SERVER_THREADS
        yield
        pool.close()

    # the interactive API pages load scripts from another server, which the content policy forbids
    app = FastAPI(title="Variant UI", docs_url=None, redoc_url=None, openapi_url=None, redirect_slashes=False,
                  lifespan=lifespan)
    store = Store(settings.vcf_dir, settings.index_dir, settings.max_variant_length, catalog_interval)
    views = ViewCache(settings.cache_mb * 10 ** 6, settings.max_queries, settings.max_waiting,
                      SERVER_THREADS - FREE_THREADS)
    app.include_router(make_router(store, views, pool, GeneModels(settings.index_dir), neighborhood))
    _add_error_handlers(app)
    _add_ui(app, settings.ui_dir)
    # the one added last is the outermost
    app.add_middleware(GZipMiddleware, minimum_size=MIN_COMPRESSED_BYTES, compresslevel=COMPRESSION_LEVEL)
    app.add_middleware(ReadOnlyMiddleware)
    return app
