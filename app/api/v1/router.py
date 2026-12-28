from fastapi import APIRouter

from app.api.v1.endpoints import academic, academic_director, academic_requests, auth, catalog, enrollments, grades, planning, profiles, student_history, student_documents, student_groups, users

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(profiles.router)
api_router.include_router(grades.router)
api_router.include_router(academic.router)
api_router.include_router(student_history.router)
api_router.include_router(student_groups.router)
api_router.include_router(student_documents.router)
api_router.include_router(enrollments.router)
api_router.include_router(catalog.router)

api_router.include_router(academic_director.router)
api_router.include_router(academic_requests.router)
api_router.include_router(planning.router)
