import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware

from .config import get_settings
from .database import Base, SessionLocal, engine
from .routers import admin, ads, applications, assessments, auth, groups, interviews, jobs, learning, payments, media, messaging, network, public, questions, recruiter, rounds, social, users
from .routers import settings as user_settings
from .routers.auth import limiter
from .services.scheduler import reminder_loop

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # In production run `alembic upgrade head`; create_all keeps first-run/dev painless.
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        try:
            payments.ensure_catalog(db)  # makes sure the price list exists on upgraded databases
            db.commit()
        except Exception:  # tables may not exist yet when migrations have not been applied
            db.rollback()
    task = asyncio.create_task(reminder_loop()) if settings.scheduler_enabled else None
    yield
    if task:
        task.cancel()


app = FastAPI(
    title=settings.app_name, version="1.0.0", lifespan=lifespan,
    description="Hire Spark: professional networking, job discovery, ATS screening, assessments and AI interviews.",
)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(SlowAPIMiddleware)
app.add_middleware(
    CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=True,
    allow_methods=["*"], allow_headers=["*"],
)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    resp = await call_next(request)
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["Referrer-Policy"] = "no-referrer"
    return resp


@app.exception_handler(Exception)
async def unhandled(_: Request, exc: Exception):
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


for r in (network.router, auth.router, users.router, jobs.router, applications.router, assessments.router,
          interviews.router, questions.router, social.router, messaging.router, admin.router, public.router, media.router, recruiter.router, rounds.router, user_settings.router, groups.router, ads.router, payments.router, learning.router):
    app.include_router(r)


@app.get("/health", tags=["meta"])
def health():
    return {"status": "ok"}
