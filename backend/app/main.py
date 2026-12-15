from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes.health import router as health_router
from app.api.routes.auth import router as auth_router
from app.api.routes.workspace import router as workspace_router
from app.api.routes.market_data import router as market_data_router
from app.core.config import Settings
from app.db.session import configure_sessions


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        factory = configure_sessions(settings)
        application.state.session_factory = factory
        try:
            yield
        finally:
            if factory is not None:
                factory.kw["bind"].dispose()

    application = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        description="Research workspace API for the Multi-Agent Stock Research Analyst.",
        lifespan=lifespan,
    )
    application.state.settings = settings

    @application.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        if request.url.path.startswith("/api/v1/auth/"):
            return JSONResponse(status_code=422, content={"detail": "Invalid authentication request"})
        return await request_validation_exception_handler(request, exc)

    @application.exception_handler(SQLAlchemyError)
    async def database_error(request: Request, exc: SQLAlchemyError):
        return JSONResponse(status_code=503, content={"detail": "Database operation unavailable"})

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_cors_origins,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )
    application.include_router(health_router, prefix="/api/v1")
    application.include_router(market_data_router, prefix="/api/v1")
    application.include_router(auth_router, prefix="/api/v1")
    application.include_router(workspace_router, prefix="/api/v1")
    return application


app = create_app()
