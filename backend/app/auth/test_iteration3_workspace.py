import pytest
import hashlib
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models import AuthorizedUser, Workspace
from app.auth.workspace_service import WorkspaceService
from app.auth.assertion_signer import AssertionSigner
from app.auth.nonce_manager import NonceManager, NonceRegistrationError


# -----------------------------------------------------------------------------
# Unit Tests for WorkspaceService (Isolated, in-memory mocks)
# -----------------------------------------------------------------------------

def test_bootstrap_new_user_workspace_success():
    """
    Verifies that bootstrapping a new user:
    1. Registers a fresh nonce independently.
    2. Computes the valid HMAC-SHA256 signature for BOOTSTRAP.
    3. Executes app_auth.bootstrap_user_and_workspace.
    4. Returns the deterministic workspace ID: ws_<hex(sha256(uid))[:16]>.
    """
    mock_db = MagicMock(spec=Session)
    uid = "firebase_alice_uid_123"
    email = "alice@example.com"
    expected_ws_id = "ws_" + hashlib.sha256(uid.encode("utf-8")).hexdigest()[:16]

    # No existing user in DB
    mock_db.query.return_value.filter.return_value.first.return_value = None
    mock_db.execute.return_value.scalar.return_value = expected_ws_id

    with patch("app.auth.workspace_service.nonce_manager.register_nonce") as mock_reg, \
         patch("app.auth.workspace_service.assertion_signer.sign_bootstrap") as mock_sign:
        mock_sign.return_value = "mock_hmac_bootstrap_sig"

        ws_id = WorkspaceService.bootstrap_user_workspace(mock_db, uid, email)
        assert ws_id == expected_ws_id

        # Verify nonce registration occurred independently
        assert mock_reg.called
        assert mock_reg.call_args[1]["identity_id"] == uid

        # Verify HMAC signing occurred
        assert mock_sign.called
        assert mock_sign.call_args[1]["uid"] == uid
        assert mock_sign.call_args[1]["email"] == email

        # Verify database function called and committed
        assert mock_db.execute.called
        assert mock_db.commit.called


def test_repeated_bootstrap_returns_existing_workspace():
    """
    Repeated bootstrap for an already provisioned user must safely return
    their existing workspace without re-creating or duplicating.
    """
    mock_db = MagicMock(spec=Session)
    uid = "firebase_bob_uid_456"
    email = "bob@example.com"
    existing_ws_id = "ws_bob_existing_01"

    existing_user = AuthorizedUser(
        email=email,
        uid=uid,
        status="Active",
        role="User",
        active_workspace_id=existing_ws_id,
        is_aws_authorized=False
    )
    existing_ws = Workspace(
        id=existing_ws_id,
        owner_uid=uid,
        workspace_name="Personal Workspace",
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc)
    )

    # First query (check by email) returns existing_user
    # Second query (check by uid) returns existing_user
    # Third query (check workspace) returns existing_ws
    mock_db.query.return_value.filter.return_value.first.side_effect = [
        existing_user,  # email check
        existing_user,  # uid check
        existing_ws     # workspace check
    ]

    ws_id = WorkspaceService.bootstrap_user_workspace(mock_db, uid, email)
    assert ws_id == existing_ws_id
    # Database bootstrap function does not need to be called again
    assert not mock_db.execute.called


def test_bootstrap_rejects_conflicting_uid_binding():
    """
    If an existing user record with email 'carol@example.com' is already bound to UID A,
    an attempt to bootstrap with UID B must raise HTTP 409 Conflict.
    """
    mock_db = MagicMock(spec=Session)
    email = "carol@example.com"
    existing_user_with_uid_a = AuthorizedUser(
        email=email,
        uid="uid_A_legitimate",
        status="Active"
    )
    mock_db.query.return_value.filter.return_value.first.return_value = existing_user_with_uid_a

    with pytest.raises(HTTPException) as exc_info:
        WorkspaceService.bootstrap_user_workspace(mock_db, uid="uid_B_intruder", email=email)

    assert exc_info.value.status_code == 409
    assert "Identity Conflict" in exc_info.value.detail


def test_bootstrap_workspace_ownership_mismatch_rejected():
    """
    If an existing user record points to a workspace that is owned by a different UID,
    WorkspaceService must detect the ownership mismatch and raise HTTP 403 Forbidden.
    """
    mock_db = MagicMock(spec=Session)
    uid = "uid_victim"
    email = "victim@example.com"
    compromised_ws_id = "ws_attacker"

    user = AuthorizedUser(email=email, uid=uid, active_workspace_id=compromised_ws_id)
    # Workspace is owned by someone else!
    foreign_ws = Workspace(id=compromised_ws_id, owner_uid="uid_attacker")

    mock_db.query.return_value.filter.return_value.first.side_effect = [
        user,        # email check
        user,        # uid check
        foreign_ws   # workspace check
    ]

    with pytest.raises(HTTPException) as exc_info:
        WorkspaceService.bootstrap_user_workspace(mock_db, uid, email)

    assert exc_info.value.status_code == 403
    assert "Workspace ownership mismatch" in exc_info.value.detail


def test_get_user_workspace_prevents_cross_workspace_snooping():
    """
    A user cannot access another user's workspace by passing another workspace ID
    in the query parameters.
    """
    mock_db = MagicMock(spec=Session)
    user = AuthorizedUser(
        email="dave@example.com",
        uid="uid_dave",
        active_workspace_id="ws_dave_personal"
    )

    # Dave tries to query Alice's workspace "ws_alice"
    with pytest.raises(HTTPException) as exc_info:
        WorkspaceService.get_user_workspace(
            db=mock_db,
            current_user=user,
            requested_workspace_id="ws_alice"
        )

    assert exc_info.value.status_code == 403
    assert "Access Denied" in exc_info.value.detail


def test_get_user_workspace_success():
    """
    Querying the user's own workspace metadata succeeds and returns the Workspace model.
    """
    mock_db = MagicMock(spec=Session)
    user = AuthorizedUser(
        email="eve@example.com",
        uid="uid_eve",
        active_workspace_id="ws_eve_personal"
    )
    eve_ws = Workspace(
        id="ws_eve_personal",
        owner_uid="uid_eve",
        workspace_name="Eve Personal Workspace"
    )
    mock_db.query.return_value.filter.return_value.first.return_value = eve_ws

    res = WorkspaceService.get_user_workspace(
        db=mock_db,
        current_user=user,
        requested_workspace_id="ws_eve_personal"
    )
    assert res.id == "ws_eve_personal"
    assert res.owner_uid == "uid_eve"


def test_normal_bootstrap_admin_email_does_not_grant_aws_authorization():
    """
    CRITICAL INVARIANT TEST:
    Even if the email matches the administrator ('arsheencontractor26@gmail.com'),
    the normal user bootstrap route MUST NOT set is_aws_authorized = True.
    AWS authorization is strictly decoupled and can only be granted via
    the controlled, approved administrator enrollment procedure.
    """
    from app.routes.auth import bootstrap_user
    mock_db = MagicMock(spec=Session)

    admin_user = AuthorizedUser(
        email="arsheencontractor26@gmail.com",
        uid="uid_admin_firebase",
        status="Active",
        role="Admin",
        is_aws_authorized=False,  # Normal user model state
        active_workspace_id=None
    )

    with patch("app.auth.workspace_service.WorkspaceService.bootstrap_user_workspace") as mock_boot:
        mock_boot.return_value = "ws_primary_finops"

        resp = bootstrap_user(current_user=admin_user, db=mock_db)

        # Invariant check: Response must reflect is_aws_authorized is False
        assert resp.email == "arsheencontractor26@gmail.com"
        assert resp.is_aws_authorized is False

