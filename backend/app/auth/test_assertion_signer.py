import pytest
from datetime import datetime, timezone, timedelta
import hmac
import hashlib
from app.auth.assertion_signer import AssertionSigner


def test_signer_validates_32_byte_key():
    # Valid 32-byte (64 hex characters) key
    valid_key = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"
    signer = AssertionSigner(valid_key)
    signer.validate_key()
    assert len(signer.key_bytes) == 32

    # Empty key
    empty_signer = AssertionSigner("")
    with pytest.raises(ValueError, match="Signing key is uninitialized"):
        empty_signer.validate_key()

    # Short key (16 bytes / 32 hex)
    short_key = "0123456789abcdef0123456789abcdef"
    short_signer = AssertionSigner(short_key)
    with pytest.raises(ValueError, match="Invalid signing key length"):
        short_signer.validate_key()

    # Invalid hex string
    with pytest.raises(ValueError, match="valid hex-encoded string"):
        AssertionSigner("invalid_non_hex_key")


def test_signer_session_context_format_and_verification():
    key_hex = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"
    signer = AssertionSigner(key_hex)

    fixed_exp = datetime(2026, 11, 13, 16, 45, 0, tzinfo=timezone.utc)
    uid = "firebase_test_uid_123"
    nonce = "a1b2c3d4e5f67890"

    # Compute expected HMAC manually
    expected_msg = f"SESSION_CONTEXT:{uid}:2026-11-13T16:45:00Z:{nonce}".encode("utf-8")
    expected_hmac = hmac.new(bytes.fromhex(key_hex), expected_msg, hashlib.sha256).hexdigest()

    sig = signer.sign_session_context(uid, fixed_exp, nonce)
    assert sig == expected_hmac
    assert signer.verify_signature(sig, expected_hmac) is True

    # Tampering test: altered UID must fail verification
    altered_sig = signer.sign_session_context("different_uid", fixed_exp, nonce)
    assert signer.verify_signature(sig, altered_sig) is False


def test_signer_bootstrap_format():
    key_hex = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"
    signer = AssertionSigner(key_hex)

    fixed_exp = datetime(2026, 11, 13, 17, 0, 0, tzinfo=timezone.utc)
    uid = "firebase_user_456"
    email = "user@test.local"
    nonce = "nonce_boot_999"

    expected_msg = f"BOOTSTRAP:{uid}:{email}:2026-11-13T17:00:00Z:{nonce}".encode("utf-8")
    expected_hmac = hmac.new(bytes.fromhex(key_hex), expected_msg, hashlib.sha256).hexdigest()

    sig = signer.sign_bootstrap(uid, email, fixed_exp, nonce)
    assert sig == expected_hmac
    assert signer.verify_signature(sig, expected_hmac) is True


def test_signer_admin_enroll_format():
    key_hex = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"
    signer = AssertionSigner(key_hex)

    fixed_exp = datetime(2026, 11, 13, 17, 30, 0, tzinfo=timezone.utc)
    uid = "firebase_admin_actual_uid"
    email = "arsheencontractor26@gmail.com"
    nonce = "admin_nonce_777"

    expected_msg = f"ADMIN_ENROLL:{uid}:{email}:2026-11-13T17:30:00Z:{nonce}".encode("utf-8")
    expected_hmac = hmac.new(bytes.fromhex(key_hex), expected_msg, hashlib.sha256).hexdigest()

    sig = signer.sign_admin_enroll(uid, email, fixed_exp, nonce)
    assert sig == expected_hmac
    assert signer.verify_signature(sig, expected_hmac) is True


def test_signer_worker_context_format():
    key_hex = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"
    signer = AssertionSigner(key_hex)

    fixed_exp = datetime(2026, 11, 13, 18, 0, 0, tzinfo=timezone.utc)
    worker_id = "worker_collector"
    nonce = "worker_nonce_555"

    expected_msg = f"WORKER_CONTEXT:{worker_id}:2026-11-13T18:00:00Z:{nonce}".encode("utf-8")
    expected_hmac = hmac.new(bytes.fromhex(key_hex), expected_msg, hashlib.sha256).hexdigest()

    sig = signer.sign_worker_context(worker_id, fixed_exp, nonce)
    assert sig == expected_hmac
    assert signer.verify_signature(sig, expected_hmac) is True

