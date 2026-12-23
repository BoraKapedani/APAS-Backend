from app.api.v1.endpoints.auth import router as auth_router
from app.api.v1.endpoints.users import _new_temporary_password, router as users_router
from app.schemas.users import ProvisionUserRequest


def test_account_provisioning_routes_are_registered():
    paths = {route.path for route in users_router.routes}
    assert "/users/provision" in paths
    assert "/users/import-students" in paths


def test_first_login_password_change_route_is_registered():
    paths = {route.path for route in auth_router.routes}
    assert "/auth/change-password" in paths


def test_student_and_professor_provisioning_payloads():
    student = ProvisionUserRequest(
        full_name="Test Student",
        email="student@example.edu",
        role_name="Student",
        program_id=1,
        student_number="TEST-001",
        enrollment_year=2026,
    )
    professor = ProvisionUserRequest(
        full_name="Test Professor",
        email="professor@example.edu",
        role_name="Professor",
        department_id=1,
    )
    assert student.role_name == "Student"
    assert professor.role_name == "Professor"


def test_temporary_passwords_are_random_and_long_enough():
    first = _new_temporary_password()
    second = _new_temporary_password()
    assert len(first) >= 12
    assert first != second
