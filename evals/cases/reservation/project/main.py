from config import settings
import time
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware


from routers import courts, bookings, auth


app = FastAPI(title=settings.app_title)

app.add_middleware(
    CORSMiddleware,
    allow_origins= settings.cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(courts.router)
app.include_router(bookings.router)
app.include_router(auth.router)


@app.middleware("http")
async def add_process_time(request: Request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    duration_ms = (time.perf_counter() - start) * 1000
    response.headers["X-process-time"] = f"{duration_ms:.1f}ms"
    return response

@app.exception_handler(Exception)
async def unexpected_error_handler(request: Request, exc: Exception) -> JSONResponse:
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


@app.get("/")
def home() -> dict:
    return {"message": "Bienvenue sur l'API de réservation"}


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}