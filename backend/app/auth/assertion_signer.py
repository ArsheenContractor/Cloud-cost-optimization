import hmac
import hashlib
from datetime import datetime, timezone
from typing import Union
from app.config import settings


class AssertionSigner:
    """
    Cryptographic service for generating and verifying HMAC-SHA256 assertions
    passed from the FastAPI backend to PostgreSQL app_auth security functions.
    
    Adheres strictly to the frozen Stage 1 & 2 assertion specifications:
    - SESSION_CONTEXT:<uid>:<exp_iso>:<nonce>
    - WORKER_CONTEXT:<worker_id>:<exp_iso>:<nonce>
    - BOOTSTRAP:<uid>:<email>:<exp_iso>:<nonce>
    - ADMIN_ENROLL:<uid>:<email>:<exp_iso>:<nonce>
    - EMAIL_SYNC:<uid>:<new_email>:<exp_iso>:<nonce>
    """

    def __init__(self, key_hex: str = None):
        raw_key = key_hex if key_hex is not None else settings.DB_SIGNING_KEY
        if not raw_key:
            self._key_bytes = b""
        else:
            try:
                self._key_bytes = bytes.fromhex(raw_key.strip())
            except ValueError as e:
                raise ValueError(f"DB_SIGNING_KEY must be a valid hex-encoded string: {e}")

    @property
    def key_bytes(self) -> bytes:
        return self._key_bytes

    def validate_key(self) -> None:
        """Validates that the signing secret is initialized and exactly 32 bytes (256 bits)."""
        if not self._key_bytes:
            raise ValueError("Signing key is uninitialized. DB_SIGNING_KEY must be set in configuration.")
        if len(self._key_bytes) != 32:
            raise ValueError(
                f"Invalid signing key length: expected exactly 32 bytes (64 hex characters), got {len(self._key_bytes)} bytes."
            )

    @staticmethod
    def format_iso_timestamp(dt: datetime) -> str:
        """
        Formats datetime into canonical ISO 8601 UTC string matching PostgreSQL:
        YYYY-MM-DD"T"HH24:MI:SS"Z"
        """
        if dt.tzinfo is None:
            # Assume UTC if naive
            dt = dt.replace(tzinfo=timezone.utc)
        else:
            dt = dt.astimezone(timezone.utc)
        return dt.strftime("%Y-%m-%dT%H:%M:%SZ")

    def _compute_hmac(self, message: str) -> str:
        self.validate_key()
        msg_bytes = message.encode("utf-8")
        return hmac.new(self._key_bytes, msg_bytes, hashlib.sha256).hexdigest()

    def sign_session_context(self, uid: str, exp: datetime, nonce: str) -> str:
        exp_iso = self.format_iso_timestamp(exp)
        message = f"SESSION_CONTEXT:{uid}:{exp_iso}:{nonce}"
        return self._compute_hmac(message)

    def sign_worker_context(self, worker_id: str, exp: datetime, nonce: str) -> str:
        exp_iso = self.format_iso_timestamp(exp)
        message = f"WORKER_CONTEXT:{worker_id}:{exp_iso}:{nonce}"
        return self._compute_hmac(message)

    def sign_bootstrap(self, uid: str, email: str, exp: datetime, nonce: str) -> str:
        exp_iso = self.format_iso_timestamp(exp)
        message = f"BOOTSTRAP:{uid}:{email}:{exp_iso}:{nonce}"
        return self._compute_hmac(message)

    def sign_admin_enroll(self, uid: str, email: str, exp: datetime, nonce: str) -> str:
        exp_iso = self.format_iso_timestamp(exp)
        message = f"ADMIN_ENROLL:{uid}:{email}:{exp_iso}:{nonce}"
        return self._compute_hmac(message)

    def sign_email_sync(self, uid: str, new_email: str, exp: datetime, nonce: str) -> str:
        exp_iso = self.format_iso_timestamp(exp)
        message = f"EMAIL_SYNC:{uid}:{new_email}:{exp_iso}:{nonce}"
        return self._compute_hmac(message)

    def verify_signature(self, calculated_sig: str, presented_sig: str) -> bool:
        """Constant-time signature verification using hmac.compare_digest."""
        if not calculated_sig or not presented_sig:
            return False
        return hmac.compare_digest(calculated_sig.lower(), presented_sig.lower())


# Default global instance using configuration settings
assertion_signer = AssertionSigner()

