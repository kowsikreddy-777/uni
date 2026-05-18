"""
Clean terminal output for the API server.

Access log format (one line per request):
  12:07:09  POST    /api/v1/auth/login                       200   5ms
  12:07:09  GET     /api/v1/clients                          200  10ms
  12:07:09  DELETE  /api/v1/invoices/abc                     422   3ms

App log format:
  12:07:09  INFO      Server started on http://localhost:8000
  12:07:09  WARNING   Something worth noting
  12:07:09  ERROR     Something went wrong
"""
import logging
import sys
import time
from typing import Callable
from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from app.core.config import settings

# ── ANSI colors ───────────────────────────────────────────────────────────────
def _c(code: str) -> str:
    return f"\x1b[{code}m"

RESET   = _c("0")
BOLD    = _c("1")
DIM     = _c("2")
GREEN   = _c("32")
YELLOW  = _c("33")
RED     = _c("31")
CYAN    = _c("36")
BLUE    = _c("34")
GRAY    = _c("90")
WHITE   = _c("97")
MAGENTA = _c("35")
BG_RED  = _c("41")

METHOD_COLORS = {
    "GET":    CYAN,
    "POST":   GREEN,
    "PATCH":  YELLOW,
    "PUT":    YELLOW,
    "DELETE": RED,
}

LEVEL_COLORS = {
    "DEBUG":    GRAY,
    "INFO":     GREEN,
    "WARNING":  YELLOW,
    "ERROR":    RED,
    "CRITICAL": BG_RED + WHITE,
}


def _status_color(code: int) -> str:
    if code < 300:
        return GREEN
    if code < 400:
        return CYAN
    if code < 500:
        return YELLOW
    return RED


# ── App log formatter (for logger.info / logger.error etc.) ──────────────────
class AppFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        ts = time.strftime("%H:%M:%S")
        level = record.levelname
        lc = LEVEL_COLORS.get(level, "")
        level_str = lc + BOLD + f"{level:<8}" + RESET
        msg = record.getMessage()
        if record.exc_info:
            msg += "\n" + self.formatException(record.exc_info)
        return f"{DIM}{ts}{RESET}  {level_str}  {msg}"


# ── HTTP access log middleware ─────────────────────────────────────────────────
class AccessLogMiddleware(BaseHTTPMiddleware):
    """
    One clean line per HTTP request — replaces uvicorn's noisy access log.

    12:07:09  POST    /api/v1/auth/login                       200   5ms
    """

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        start = time.perf_counter()
        response = await call_next(request)
        ms = (time.perf_counter() - start) * 1000

        path = request.url.path

        # Skip health + static noise
        if path in ("/health", "/favicon.ico") or path.startswith("/uploads"):
            return response

        method = request.method
        code = response.status_code

        mc = METHOD_COLORS.get(method, WHITE)
        sc = _status_color(code)

        method_str = mc + BOLD + f"{method:<7}" + RESET
        path_display = path if len(path) <= 52 else path[:49] + "..."
        path_str = WHITE + f"{path_display:<52}" + RESET
        status_str = sc + BOLD + str(code) + RESET
        ms_str = DIM + f"{ms:.0f}ms" + RESET
        ts = time.strftime("%H:%M:%S")

        # Write directly to stdout — no logger overhead, no level prefix
        line = f"{DIM}{ts}{RESET}  {method_str}  {path_str}  {status_str}  {ms_str}\n"
        sys.stdout.write(line)
        sys.stdout.flush()

        return response


# ── Setup ─────────────────────────────────────────────────────────────────────
def setup_logging() -> None:
    level = logging.DEBUG if settings.DEBUG else logging.INFO

    handler = logging.StreamHandler(sys.stdout)
    handler.setLevel(level)
    handler.setFormatter(AppFormatter())

    root = logging.getLogger()
    root.handlers.clear()
    root.setLevel(level)
    root.addHandler(handler)

    # ── Kill SQLAlchemy SQL output completely ─────────────────────────────────
    for name in (
        "sqlalchemy",
        "sqlalchemy.engine",
        "sqlalchemy.engine.Engine",
        "sqlalchemy.pool",
        "sqlalchemy.dialects",
        "sqlalchemy.orm",
    ):
        lg = logging.getLogger(name)
        lg.setLevel(logging.WARNING)
        lg.propagate = False

    # ── Kill uvicorn's own access log (replaced by AccessLogMiddleware) ───────
    logging.getLogger("uvicorn.access").setLevel(logging.CRITICAL)
    logging.getLogger("uvicorn.access").propagate = False
    logging.getLogger("uvicorn.error").setLevel(logging.WARNING)
    logging.getLogger("uvicorn").setLevel(logging.WARNING)

    # ── Kill other noisy libraries ────────────────────────────────────────────
    for name in (
        "watchfiles", "watchfiles.main",
        "multipart", "httpx", "httpcore",
        "celery", "kombu", "redis", "aioredis",
        "passlib", "PIL", "boto3", "botocore",
        "asyncio",
    ):
        logging.getLogger(name).setLevel(logging.WARNING)


def print_startup_banner(host: str = "0.0.0.0", port: int = 8000) -> None:
    """Print a clean startup banner after the server is ready."""
    lines = [
        "",
        f"  {GREEN}{BOLD}▶  API Server ready{RESET}",
        f"  {CYAN}Local:{RESET}   http://localhost:{port}",
        f"  {CYAN}Docs:{RESET}    http://localhost:{port}/docs",
        f"  {DIM}Press Ctrl+C to stop{RESET}",
        "",
    ]
    sys.stdout.write("\n".join(lines) + "\n")
    sys.stdout.flush()


# ── Named loggers ─────────────────────────────────────────────────────────────
logger = logging.getLogger("app")
