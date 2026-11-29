import pytest
import sqlite3
from datetime import datetime, timezone, timedelta
from unittest.mock import MagicMock, patch
from sqlalchemy import create_engine, text
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials

from app.auth.nonce_manager import (
    NonceManager,
    NonceRegistrationError,
    ASSERTION_MAX_TTL_MINUTES,
    NONCE_CLEANUP_RETENTION_MINUTES,
)
from app.auth.assertion_signer import AssertionSigner
from app.models import AuthorizedUser


# -----------------------------------------------------------------------------
# Fixture: In-Memory SQLite Database simulating app_auth.consumed_nonces
# -----------------------------------------------------------------------------
@pytest.fixture
def mock_sqlite_engine():
    # SQLite in-memory database with table matching schema
    engine = create_engine("sqlite:///:memory:")
    with engine.connect() as conn:
        conn.execute(text("""
            CREATE TABLE consumed_nonces (
                nonce VARCHAR(64) PRIMARY KEY,
                identity_id VARCHAR(128) NOT NULL,
                consumed_at TIMESTAMP NOT NULL,
                expires_at TIMESTAMP NOT NULL
            );
        """))
        conn.commit()
    return engine


# -----------------------------------------------------------------------------
# 1. NonceManager Tests
# -----------------------------------------------------------------------------
def test_nonce_generation_uniqueness():
    mgr = NonceManager()
    nonces = {mgr.generate_nonce() for _ in range(1000)}
    assert len(nonces) == 1000  # All 1000 generated nonces must be completely unique
    for n in nonces:
        assert len(n) == 32  # 16 bytes = 32 hex chars


def test_nonce_expiry_bounding():
    mgr = NonceManager()
    now_utc = datetime.now(timezone.utc)

    # Default expiry is bounded to 5 minutes
    exp_default = mgr.calculate_expiry()
    assert (exp_default - now_utc) <= timedelta(minutes=5, seconds=2)
    assert (exp_default - now_utc) >= timedelta(minutes=4, seconds=58)

    # Requesting 10 minutes must be capped at 5 minutes
    exp_capped = mgr.calculate_expiry(ttl_minutes=10)
    assert (exp_capped - now_utc) <= timedelta(minutes=5, seconds=2)


def test_nonce_registration_and_duplicate_rejection(mock_sqlite_engine):
    mgr = NonceManager(table_name="consumed_nonces")
    nonce = mgr.generate_nonce()
    uid = "firebase_user_123"
    exp = datetime.now(timezone.utc) + timedelta(minutes=4)

    with patch.object(mgr, "_get_engine", return_value=mock_sqlite_engine):
        # First registration succeeds
        assert mgr.register_nonce(nonce, uid, exp) is True

        # Duplicate registration with same nonce MUST raise NonceRegistrationError
        with pytest.raises(NonceRegistrationError, match="Duplicate nonce registration rejected"):
            mgr.register_nonce(nonce, uid, exp)


def test_nonce_ttl_exceeded_rejection():
    mgr = NonceManager()
    nonce = mgr.generate_nonce()
    uid = "firebase_user_123"
    # Expiry 6 minutes in the future (> 5 min limit)
    excessive_exp = datetime.now(timezone.utc) + timedelta(minutes=6)

    with pytest.raises(NonceRegistrationError, match="Assertion TTL cannot exceed 5 minutes"):
        mgr.register_nonce(nonce, uid, excessive_exp)

    # Expired timestamp in past
    past_exp = datetime.now(timezone.utc) - timedelta(minutes=1)
    with pytest.raises(NonceRegistrationError, match="expires_at must be in the future"):
        mgr.register_nonce(nonce, uid, past_exp)


def test_nonce_persistence_after_simulated_business_transaction_rollback(mock_sqlite_engine):
    """
    Proves that because nonce registration commits independently,
    a subsequent rollback of a business transaction leaves the nonce
    permanently recorded and prevents re-use.
    """
    mgr = NonceManager(table_name="consumed_nonces")
    nonce = mgr.generate_nonce()
    uid = "firebase_user_rollback_test"
    exp = datetime.now(timezone.utc) + timedelta(minutes=4)

    with patch.object(mgr, "_get_engine", return_value=mock_sqlite_engine):
        # 1. Nonce commits independently
        mgr.register_nonce(nonce, uid, exp)

        # 2. Simulate separate business transaction that fails and rolls back
        with mock_sqlite_engine.connect() as biz_conn:
            trans = biz_conn.begin()
            # Query verify nonce is visible
            row = biz_conn.execute(
                text("SELECT identity_id FROM consumed_nonces WHERE nonce = :n"),
                {"n": nonce}
            ).fetchone()
            assert row[0] == uid
            # Intentional business rollback
            trans.rollback()

        # 3. Nonce remains committed in database
        with mock_sqlite_engine.connect() as verify_conn:
            row = verify_conn.execute(
                text("SELECT count(*) FROM consumed_nonces WHERE nonce = :n"),
                {"n": nonce}
            ).fetchone()
            assert row[0] == 1

        # 4. Attempting to register the same nonce again is strictly rejected
        with pytest.raises(NonceRegistrationError):
            mgr.register_nonce(nonce, uid, exp)


def test_nonce_cleanup_safe_retention_window(mock_sqlite_engine):
    mgr = NonceManager(table_name="consumed_nonces")
    now_utc = datetime.now(timezone.utc)

    # Insert 3 nonces:
    # 1. Active: expires in 3 minutes
    # 2. Expired 5 minutes ago (within 10-minute retention window, MUST NOT be deleted)
    # 3. Expired 15 minutes ago (beyond 10-minute retention window, MUST be deleted)
    n_active = "nonce_active"
    n_recent_expired = "nonce_recent_expired"
    n_old_expired = "nonce_old_expired"

    with mock_sqlite_engine.connect() as conn:
        conn.execute(text("""
            INSERT INTO consumed_nonces (nonce, identity_id, consumed_at, expires_at)
            VALUES 
                ('nonce_active', 'uid1', :now, :exp_active),
                ('nonce_recent_expired', 'uid2', :past_5, :exp_recent),
                ('nonce_old_expired', 'uid3', :past_20, :exp_old)
        """), {
            "now": now_utc,
            "exp_active": now_utc + timedelta(minutes=3),
            "past_5": now_utc - timedelta(minutes=5),
            "exp_recent": now_utc - timedelta(minutes=5),
            "past_20": now_utc - timedelta(minutes=20),
            "exp_old": now_utc - timedelta(minutes=15)
        })
        conn.commit()

    with patch.object(mgr, "_get_engine", return_value=mock_sqlite_engine):
        purged = mgr.cleanup_expired_nonces()
        assert purged == 1  # Exactly 1 row older than 10 minutes past expiry

    with mock_sqlite_engine.connect() as conn:
        remaining = [r[0] for r in conn.execute(text("SELECT nonce FROM consumed_nonces")).fetchall()]
        assert "nonce_active" in remaining
        assert "nonce_recent_expired" in remaining
        assert "nonce_old_expired" not in remaining


# -----------------------------------------------------------------------------
# 2. Authentication Dependencies Tests
# -----------------------------------------------------------------------------
@patch("firebase_admin.auth.verify_id_token")
def test_get_current_user_canonical_uid_and_conflicting_binding_rejection(mock_verify):
    from app.auth.dependencies import get_current_user
    mock_db = MagicMock()
    mock_creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials="valid-token-123")

    # Scenario A: Account already bound to UID "uid_alice". Token presents "uid_mallory" for same email.
    mock_verify.return_value = {
        "uid": "uid_mallory",
        "email": "alice@company.com"
    }

    alice_user = AuthorizedUser(
        email="alice@company.com",
        uid="uid_alice",  # Already bound to alice
        status="Active",
        role="User"
    )

    # First query by UID returns None; fallback query by email returns alice_user
    mock_db.query.return_value.filter.return_value.first.side_effect = [None, alice_user]

    with pytest.raises(HTTPException) as exc_info:
        get_current_user(credentials=mock_creds, db=mock_db)

    assert exc_info.value.status_code == 409
    assert "Identity Conflict" in exc_info.value.detail


@patch("firebase_admin.auth.verify_id_token")
def test_get_current_user_inactive_user_rejected(mock_verify):
    from app.auth.dependencies import get_current_user
    mock_db = MagicMock()
    mock_creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials="valid-token-123")

    mock_verify.return_value = {
        "uid": "uid_inactive",
        "email": "inactive@company.com"
    }

    inactive_user = AuthorizedUser(
        email="inactive@company.com",
        uid="uid_inactive",
        status="Inactive",
        role="User"
    )

    mock_db.query.return_value.filter.return_value.first.return_value = inactive_user

    with pytest.raises(HTTPException) as exc_info:
        get_current_user(credentials=mock_creds, db=mock_db)

    assert exc_info.value.status_code == 403
    assert "cannot access this platform" in exc_info.value.detail


@patch("firebase_admin.auth.verify_id_token")
def test_get_current_user_unauthorized_email_rejected(mock_verify):
    from app.auth.dependencies import get_current_user
    mock_db = MagicMock()
    mock_creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials="valid-token-123")

    mock_verify.return_value = {
        "uid": "uid_stranger",
        "email": "stranger@unknown.com"
    }

    # User not in database by UID or email
    mock_db.query.return_value.filter.return_value.first.side_effect = [None, None]

    with pytest.raises(HTTPException) as exc_info:
        get_current_user(credentials=mock_creds, db=mock_db)

    assert exc_info.value.status_code == 403
    assert "Access Denied" in exc_info.value.detail


@patch("firebase_admin.auth.verify_id_token")
@patch("app.auth.dependencies.nonce_manager.register_nonce")
@patch("app.auth.dependencies.assertion_signer.sign_session_context")
def test_get_current_user_generates_fresh_nonce_and_session_context(mock_sign, mock_register, mock_verify):
    from app.auth.dependencies import get_current_user
    mock_db = MagicMock()
    mock_creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials="valid-token-123")

    mock_verify.return_value = {
        "uid": "uid_bob",
        "email": "bob@company.com"
    }

    bob_user = AuthorizedUser(
        email="bob@company.com",
        uid="uid_bob",
        status="Active",
        role="Engineer",
        is_aws_authorized=False
    )
    mock_db.query.return_value.filter.return_value.first.return_value = bob_user
    mock_sign.return_value = "mock_hmac_signature_bob"

    with patch("app.auth.dependencies.settings.DB_SIGNING_KEY", "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"):
        user = get_current_user(credentials=mock_creds, db=mock_db)
        assert user.uid == "uid_bob"
        assert user.is_aws_authorized is False

        # Verify nonce registration occurred independently
        assert mock_register.called
        reg_args = mock_register.call_args[1]
        assert reg_args["identity_id"] == "uid_bob"
        assert len(reg_args["nonce"]) == 32

        # Verify HMAC signing occurred with correct identity
        assert mock_sign.called
        sign_args = mock_sign.call_args[1]
        assert sign_args["uid"] == "uid_bob"

        # Verify database session context was asserted
        assert mock_db.execute.called
