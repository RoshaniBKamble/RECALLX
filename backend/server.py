import asyncio
import json
import logging
import os
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import APIRouter, FastAPI, Request
from starlette.middleware.cors import CORSMiddleware

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / ".env")

from clerk_auth import clerk_router  # noqa: E402
from lib.pg import engine, keep_warm, run_migrations  # noqa: E402
from routers import incidents, platform, reviews, teams  # noqa: E402


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        base = {"ts": self.formatTime(record), "level": record.levelname, "logger": record.name, "msg": record.getMessage()}
        for k in ("request_id", "path", "method", "status", "duration_ms"):
            if hasattr(record, k):
                base[k] = getattr(record, k)
        return json.dumps(base)


_h = logging.StreamHandler()
_h.setFormatter(JsonFormatter())
logging.basicConfig(level=logging.INFO, handlers=[_h], force=True)
logger = logging.getLogger("recallx")


@asynccontextmanager
async def lifespan(app: FastAPI):
    await asyncio.to_thread(run_migrations)
    logger.info("database migrations applied")
    warm = asyncio.create_task(keep_warm())
    yield
    warm.cancel()
    await engine.dispose()


app = FastAPI(title="RECALLX API", version="1.0.0", lifespan=lifespan,
              description="Self-learning AI incident intelligence with Hindsight memory.")

api_router = APIRouter(prefix="/api")


@api_router.get("/")
async def root():
    return {"service": "RECALLX API", "status": "ok"}


@api_router.get("/health")
async def health():
    return {"status": "ok"}


api_router.include_router(incidents.router)
api_router.include_router(platform.router)
api_router.include_router(teams.router)
api_router.include_router(reviews.router)


@app.middleware("http")
async def access_log(request: Request, call_next):
    rid = request.headers.get("x-request-id") or uuid.uuid4().hex[:12]
    t0 = time.perf_counter()
    response = await call_next(request)
    if request.url.path.startswith("/api") and not request.url.path.startswith("/api/__clerk"):
        logger.info("request", extra={"request_id": rid, "path": request.url.path, "method": request.method,
                                      "status": response.status_code,
                                      "duration_ms": int((time.perf_counter() - t0) * 1000)})
    response.headers["x-request-id"] = rid
    return response


app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get("CORS_ORIGINS", "*").split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(clerk_router)  # /api/clerk/config and /api/__clerk/*
# Include the router in the main app (keep last)
app.include_router(api_router)
