from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .config import settings
from .database import Base, SessionLocal, engine
from .routers import auth, borrower, dev, onboarding
from .services import seed_demo

API = "/api/v1"


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(engine)
    if settings.seed_demo_data:
        with SessionLocal() as db:
            seed_demo(db)
    yield


app = FastAPI(title="Trusted Hand API", version="1.0.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=settings.origins, allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])


@app.exception_handler(RequestValidationError)
async def validation_handler(request: Request, exc: RequestValidationError):
    fields: dict[str, str] = {}
    for e in exc.errors():
        loc = [str(x) for x in e["loc"] if x not in ("body", "query", "path")]
        fields.setdefault(loc[-1] if loc else "request", e["msg"].removeprefix("Value error, "))
    return JSONResponse(status_code=422, content={"detail": next(iter(fields.values()), "Invalid request."), "fields": fields})


for r in (auth.router, onboarding.router, borrower.router, borrower.tools):
    app.include_router(r, prefix=API)
if settings.demo_mode:
    app.include_router(dev.router, prefix=API)


@app.get("/health")
def health():
    return {"status": "ok"}
