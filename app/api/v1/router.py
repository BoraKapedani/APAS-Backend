from fastapi import APIRouter

from app.api.v1.endpoints import academic, auth, enrollments, grades, profiles, users

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(profiles.router)
api_router.include_router(grades.router)
api_router.include_router(academic.router)
api_router.include_router(enrollments.router)
