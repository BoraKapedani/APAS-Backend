from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import settings

api = FastAPI(
    title=settings.APP_NAME,
    version="0.1.0",
    description="REST API for the Academic Performance Analytics System.",
)

api.include_router(api_router, prefix=settings.API_V1_PREFIX)


@api.get("/", tags=["Health"])
def root() -> dict[str, str]:
    return {"message": "APAS API is running", "version": "0.1.0"}


@api.get("/health", tags=["Health"])
def health_check() -> dict[str, str]:
    return {"status": "healthy"}


# Keep CORS outside FastAPI's exception middleware so even unhandled 500
# responses include CORS headers and the browser can show the real API error.
app = CORSMiddleware(
    app=api,
    allow_origins=settings.cors_origins,
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\\d+)?$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
