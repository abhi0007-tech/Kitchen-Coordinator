from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.database import engine
from app.config import get_settings
from app.auth import router as auth_router
from app.planning import router as planning_router
from app.groceries import router as groceries_router
from app.purchasing import router as purchasing_router
from app.assistant import router as assistant_router
from app.demo.routes import router as demo_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    get_settings().validate_api()
    # HTTP debug logs can include Authorization headers.
    logging.getLogger('httpx').setLevel(logging.WARNING)
    logging.getLogger('httpcore').setLevel(logging.WARNING)
    yield
    engine.dispose()


app = FastAPI(title="Kitchen Coordinator", lifespan=lifespan)
app.include_router(auth_router)
app.include_router(planning_router)
app.include_router(groceries_router)
app.include_router(purchasing_router)
app.include_router(assistant_router)
app.include_router(demo_router)


@app.middleware("http")
async def protect_browser_requests(request: Request, call_next):
    # SameSite cookies plus JSON-only mutations prevent cross-site form posts.
    # No CORS permissions are granted; the Vite proxy keeps requests same-origin.
    if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
        if request.headers.get("sec-fetch-site") == "cross-site":
            return JSONResponse(status_code=403, content={"detail": "Cross-site changes are not allowed."})
        if request.method != "DELETE" and request.headers.get("content-type", "").split(";")[0] != "application/json":
            return JSONResponse(status_code=415, content={"detail": "Send application/json."})
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(SQLAlchemyError)
async def database_unavailable(request: Request, exc: SQLAlchemyError):
    return JSONResponse(status_code=503, content={"detail": "Database unavailable. Please try again."},
                        headers={"Cache-Control": "no-store"})


@app.get("/api/health", responses={503: {"description": "Database unavailable"}})
def health():
    try:
        # Every request checks PostgreSQL; the context manager always releases
        # the connection, including when the query fails.
        with engine.connect() as connection:
            connection.execute(text("SELECT 1")).scalar_one()
    except SQLAlchemyError:
        return JSONResponse(
            status_code=503,
            content={"status": "unavailable", "database": "unavailable"},
            headers={"Cache-Control": "no-store"},
        )

    return JSONResponse(
        content={"status": "ok", "database": "connected"},
        headers={"Cache-Control": "no-store"},
    )


# The deploy image serves the built frontend and API at one HTTPS origin.
# Keep this mount last so it never intercepts an API route.
frontend_dist = get_settings().frontend_dist
if frontend_dist.is_dir():
    app.mount('/', StaticFiles(directory=frontend_dist, html=True), name='frontend')
