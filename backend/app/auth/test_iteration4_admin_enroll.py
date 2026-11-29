import pytest
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models import AuthorizedUser, Workspace
from app.auth.admin_enrollment_service import AdminEnrollmentService
from app.config import settings


# -----------------------------------------------------------------------------
# Unit Tests for AdminEnrollmentService
# -----------------------------------------------------------------------------

@patch("app.auth.admin_enrollment_service.auth.verify_id_token")
def test_enroll_administrator_success(mock_verify):
    """
    Validates complete successful enrollment:
    1. Valid Firebase token for 'arsheencontractor26@gmail.com' with email_verified=True.
    2. Valid approval secret matching settings.ADMIN_ENROLLMENT_SECRET.
    3. Dedicated ADMIN_ENROLL assertion and nonce generated.
    4. Database function called and final user/workspace state verified.
    """
    mock_db = MagicMock(spec=Session)
    admin_uid = "firebase_admin_uid_777"
    admin_email = "arsheencontractor26@gmail.com"
    valid_secret = "test_super_secure_approval_secret_123"

    mock_verify.return_value = {
        "uid": admin_uid,
        "email": admin_email,
        "email_verified": True
    }

    # Pre-state: existing user with email, no UID yet
    pre_user = AuthorizedUser(email=admin_email, uid=None, is_aws_authorized=False)
    # Post-state: user verified with UID and is_aws_authorized=True
    post_user = AuthorizedUser(email=admin_email, uid=admin_uid, is_aws_authorized=True, active_workspace_id="ws_primary_finops")
    post_ws = Workspace(id="ws_primary_finops", owner_uid=admin_uid, workspace_name="Primary FinOps Workspace")

    mock_db.query.return_value.filter.return_value.first.side_effect = [
        pre_user,   # Initial check
        post_user,  # Post-enrollment verification (AuthorizedUser)
        post_ws     # Post-enrollment verification (Workspace)
    ]
    mock_db.execute.return_value.scalar.return_value = "ws_primary_finops"

    with patch("app.auth.admin_enrollment_service.settings.ADMIN_ENROLLMENT_SECRET", valid_secret), \
         patch("app.auth.admin_enrollment_service.settings.DESIGNATED_ADMIN_EMAIL", admin_email), \
         patch("app.auth.admin_enrollment_service.nonce_manager.register_nonce") as mock_reg, \
         patch("app.auth.admin_enrollment_service.assertion_signer.sign_admin_enroll") as mock_sign:

        mock_sign.return_value = "mock_admin_enroll_sig"

        result = AdminEnrollmentService.enroll_administrator(
            db=mock_db,
            id_token="valid_admin_token",
            approval_secret=valid_secret
        )

        assert result["workspace_id"] == "ws_primary_finops"
        assert result["uid"] == admin_uid
        assert result["email"] == admin_email
        assert result["is_aws_authorized"] is True
        assert result["status"] == "Enrolled Successfully"

        # Assert independent nonce registration and ADMIN_ENROLL signing occurred
        assert mock_reg.called
        assert mock_sign.called
        assert mock_sign.call_args[1]["uid"] == admin_uid
        assert mock_sign.call_args[1]["email"] == admin_email


def test_enroll_administrator_invalid_approval_secret():
    """Attempting enrollment with an incorrect approval secret is rejected with 403."""
    mock_db = MagicMock(spec=Session)
    with patch("app.auth.admin_enrollment_service.settings.ADMIN_ENROLLMENT_SECRET", "correct_secret"):
        with pytest.raises(HTTPException) as exc_info:
            AdminEnrollmentService.enroll_administrator(
                db=mock_db,
                id_token="token",
                approval_secret="wrong_secret"
            )
        assert exc_info.value.status_code == 403
        assert "Invalid approval secret" in exc_info.value.detail


@patch("app.auth.admin_enrollment_service.auth.verify_id_token")
def test_enroll_administrator_incorrect_email_rejected(mock_verify):
    """Tokens presenting any email other than arsheencontractor26@gmail.com are rejected with 403."""
    mock_db = MagicMock(spec=Session)
    mock_verify.return_value = {
        "uid": "uid_imposter",
        "email": "imposter@othercompany.com",
        "email_verified": True
    }

    with patch("app.auth.admin_enrollment_service.settings.ADMIN_ENROLLMENT_SECRET", "secret"):
        with pytest.raises(HTTPException) as exc_info:
            AdminEnrollmentService.enroll_administrator(
                db=mock_db,
                id_token="token_imposter",
                approval_secret="secret"
            )
        assert exc_info.value.status_code == 403
        assert "not the designated platform administrator" in exc_info.value.detail


@patch("app.auth.admin_enrollment_service.auth.verify_id_token")
def test_enroll_administrator_unverified_email_rejected(mock_verify):
    """Tokens with email_verified = False are strictly rejected with 403."""
    mock_db = MagicMock(spec=Session)
    mock_verify.return_value = {
        "uid": "uid_admin",
        "email": "arsheencontractor26@gmail.com",
        "email_verified": False  # Email not verified in Firebase!
    }

    with patch("app.auth.admin_enrollment_service.settings.ADMIN_ENROLLMENT_SECRET", "secret"):
        with pytest.raises(HTTPException) as exc_info:
            AdminEnrollmentService.enroll_administrator(
                db=mock_db,
                id_token="token",
                approval_secret="secret"
            )
        assert exc_info.value.status_code == 403
        assert "email must be verified" in exc_info.value.detail


@patch("app.auth.admin_enrollment_service.auth.verify_id_token")
def test_enroll_administrator_conflicting_uid_rejected(mock_verify):
    """
    If the administrator account is already bound to UID 'uid_original',
    an attempt to enroll with a different UID 'uid_conflicting' is rejected with 409.
    """
    mock_db = MagicMock(spec=Session)
    admin_email = "arsheencontractor26@gmail.com"

    mock_verify.return_value = {
        "uid": "uid_conflicting",
        "email": admin_email,
        "email_verified": True
    }

    existing_bound_admin = AuthorizedUser(
        email=admin_email,
        uid="uid_original",  # Already bound to original UID
        is_aws_authorized=True
    )
    mock_db.query.return_value.filter.return_value.first.return_value = existing_bound_admin

    with patch("app.auth.admin_enrollment_service.settings.ADMIN_ENROLLMENT_SECRET", "secret"):
        with pytest.raises(HTTPException) as exc_info:
            AdminEnrollmentService.enroll_administrator(
                db=mock_db,
                id_token="token",
                approval_secret="secret"
            )
        assert exc_info.value.status_code == 409
        assert "already bound to UID 'uid_original'" in exc_info.value.detail


@patch("app.auth.admin_enrollment_service.auth.verify_id_token")
def test_enroll_administrator_duplicate_enrollment_is_idempotent(mock_verify):
    """
    Subsequent enrollment calls with the already-bound legitimate UID
    safely return the enrolled state without error or mutation.
    """
    mock_db = MagicMock(spec=Session)
    admin_uid = "uid_legit_admin"
    admin_email = "arsheencontractor26@gmail.com"

    mock_verify.return_value = {
        "uid": admin_uid,
        "email": admin_email,
        "email_verified": True
    }

    existing_enrolled_admin = AuthorizedUser(
        email=admin_email,
        uid=admin_uid,
        is_aws_authorized=True,
        active_workspace_id="ws_primary_finops"
    )
    mock_db.query.return_value.filter.return_value.first.return_value = existing_enrolled_admin

    with patch("app.auth.admin_enrollment_service.settings.ADMIN_ENROLLMENT_SECRET", "secret"):
        existing_ws = Workspace(id="ws_primary_finops", owner_uid=admin_uid)
        mock_db.query.return_value.filter.return_value.first.side_effect = [
            existing_enrolled_admin,  # User check
            existing_ws               # Workspace ownership check
        ]

        result = AdminEnrollmentService.enroll_administrator(
            db=mock_db,
            id_token="token",
            approval_secret="secret"
        )
        assert result["status"] == "Already Enrolled"
        assert result["is_aws_authorized"] is True
        assert result["workspace_id"] == "ws_primary_finops"
        # Admin enroll function not called again; session context asserted for RLS verification
        assert not any("enroll_designated_administrator" in str(call[0][0]) for call in mock_db.execute.call_args_list)
        assert any("assert_session_context" in str(call[0][0]) for call in mock_db.execute.call_args_list)


@patch("app.auth.admin_enrollment_service.auth.verify_id_token")
def test_duplicate_enrollment_rejects_mismatched_primary_workspace(mock_verify):
    """
    If duplicate enrollment is called but ws_primary_finops is owned by someone else,
    it must raise HTTP 409 Conflict rather than falsely returning success.
    """
    mock_db = MagicMock(spec=Session)
    admin_uid = "uid_admin_123"
    admin_email = "arsheencontractor26@gmail.com"

    mock_verify.return_value = {
        "uid": admin_uid,
        "email": admin_email,
        "email_verified": True
    }

    existing_admin = AuthorizedUser(
        email=admin_email,
        uid=admin_uid,
        is_aws_authorized=True,
        active_workspace_id="ws_primary_finops"
    )
    # Workspace owned by someone else!
    mismatched_ws = Workspace(id="ws_primary_finops", owner_uid="uid_foreign_owner")

    mock_db.query.return_value.filter.return_value.first.side_effect = [
        existing_admin,
        mismatched_ws
    ]

    with patch("app.auth.admin_enrollment_service.settings.ADMIN_ENROLLMENT_SECRET", "secret"):
        with pytest.raises(HTTPException) as exc_info:
            AdminEnrollmentService.enroll_administrator(
                db=mock_db,
                id_token="token",
                approval_secret="secret"
            )
        assert exc_info.value.status_code == 409
        assert "Primary Workspace Conflict" in exc_info.value.detail


@patch("app.auth.admin_enrollment_service.auth.verify_id_token")
def test_enroll_administrator_invalid_firebase_token_rejected(mock_verify):
    """Invalid Firebase tokens raise HTTP 401 Unauthorized."""
    from firebase_admin import auth as fb_auth
    mock_db = MagicMock(spec=Session)
    mock_verify.side_effect = fb_auth.InvalidIdTokenError("Invalid token signature")

    with patch("app.auth.admin_enrollment_service.settings.ADMIN_ENROLLMENT_SECRET", "secret"):
        with pytest.raises(HTTPException) as exc_info:
            AdminEnrollmentService.enroll_administrator(
                db=mock_db,
                id_token="tampered_token",
                approval_secret="secret"
            )
        assert exc_info.value.status_code == 401
        assert "Firebase ID token is invalid" in exc_info.value.detail


def test_enroll_administrator_empty_configured_or_provided_secret_fails_closed():
    """If ADMIN_ENROLLMENT_SECRET is unset or empty, enrollment fails closed with 403."""
    mock_db = MagicMock(spec=Session)
    
    # Empty configured secret
    with patch("app.auth.admin_enrollment_service.settings.ADMIN_ENROLLMENT_SECRET", ""):
        with pytest.raises(HTTPException) as exc_info:
            AdminEnrollmentService.enroll_administrator(
                db=mock_db,
                id_token="token",
                approval_secret="some_secret"
            )
        assert exc_info.value.status_code == 403
        assert "disabled or unapproved" in exc_info.value.detail

    # Empty provided secret
    with patch("app.auth.admin_enrollment_service.settings.ADMIN_ENROLLMENT_SECRET", "configured_secret"):
        with pytest.raises(HTTPException) as exc_info:
            AdminEnrollmentService.enroll_administrator(
                db=mock_db,
                id_token="token",
                approval_secret=""
            )
        assert exc_info.value.status_code == 403
        assert "disabled or unapproved" in exc_info.value.detail



@patch("app.auth.admin_enrollment_service.auth.verify_id_token")
def test_failed_enrollment_leaves_no_partial_state(mock_verify):
    """
    If the database function fails or throws, a database rollback is executed
    and no partial state is left committed.
    """
    mock_db = MagicMock(spec=Session)
    admin_uid = "uid_admin_err"
    admin_email = "arsheencontractor26@gmail.com"

    mock_verify.return_value = {
        "uid": admin_uid,
        "email": admin_email,
        "email_verified": True
    }

    pre_user = AuthorizedUser(email=admin_email, uid=None, is_aws_authorized=False)
    mock_db.query.return_value.filter.return_value.first.return_value = pre_user
    # First execute is session context assertion (succeeds), second is enrollment mutation (fails)
    mock_db.execute.side_effect = [
        MagicMock(scalar=lambda: True),
        RuntimeError("Simulated DB connection drop")
    ]

    with patch("app.auth.admin_enrollment_service.settings.ADMIN_ENROLLMENT_SECRET", "secret"), \
         patch("app.auth.admin_enrollment_service.nonce_manager.register_nonce"), \
         patch("app.auth.admin_enrollment_service.assertion_signer.sign_admin_enroll", return_value="mock_sig"):

        with pytest.raises(HTTPException) as exc_info:
            AdminEnrollmentService.enroll_administrator(
                db=mock_db,
                id_token="token",
                approval_secret="secret"
            )
        assert exc_info.value.status_code == 500
        # Rollback must be explicitly called
        assert mock_db.rollback.called
