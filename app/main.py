from contextlib import asynccontextmanager
from fastapi import FastAPI, Request

from app.config import get_settings
from app.db import Base, engine
from app.routes import auth, doctor, patient, photos, staff

settings = get_settings()


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(title=settings.app_name, lifespan=lifespan)


@app.middleware("http")
async def no_store_authenticated_pages(request: Request, call_next):
    response = await call_next(request)
    if request.url.path.startswith(("/staff", "/doctor", "/patient", "/photos")):
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
    return response

app.include_router(auth.router)
app.include_router(staff.router)
app.include_router(doctor.router)
app.include_router(patient.router)
app.include_router(photos.router)


@app.get("/health")
def health_check() -> dict[str, str]:
    """Return basic service health status."""
    return {
        "status": "ok",
        "app": settings.app_name,
        "environment": settings.environment,
    }
