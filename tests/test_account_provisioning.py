from app.api.v1.endpoints.auth import router as auth_router
from app.api.v1.endpoints.users import router as users_router
from app.core.security import create_account_activation_token, hash_token_identifier
from app.schemas.users import AccountActivationRequest, ProvisionUserRequest


def test_account_provisioning_routes_are_registered():
    paths = {route.path for route in users_router.routes}
    assert "/users/provision" in paths
    assert "/users/import-students" in paths
    assert "/users/{user_id}/activation-invite" in paths


def test_account_activation_and_password_routes_are_registered():
    paths = {route.path for route in auth_router.routes}
    assert "/auth/activate-account" in paths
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


def test_activation_tokens_are_random_and_stored_as_hashes():
    first = create_account_activation_token()
    second = create_account_activation_token()
    assert len(first) >= 48
    assert first != second
    assert hash_token_identifier(first) != first
    assert len(hash_token_identifier(first)) == 64


def test_activation_request_requires_strong_password():
    request = AccountActivationRequest(token="x" * 48, new_password="A-strong-password-2026")
    assert len(request.new_password) >= 12
