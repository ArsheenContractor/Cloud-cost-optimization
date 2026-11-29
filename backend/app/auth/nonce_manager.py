import secrets
from datetime import datetime, timezone, timedelta
from typing import Optional
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.exc import IntegrityError
from app.config import settings

# Enforce strict 5-minute TTL per frozen Stage 1 & 2 specification
ASSERTION_MAX_TTL_MINUTES = 5
NONCE_CLEANUP_RETENTION_MINUTES = 10  # Purge only after expires_at + 10 minutes


class NonceRegistrationError(Exception):
    """Raised when nonce registration fails or collision occurs."""
    pass


class NonceManager:
    """
    Manages the lifecycle of assertion nonces, guaranteeing:
    1. Cryptographically secure nonce generation.
    2. Independent dedicated database connection for nonce registration.
    3. Immediate commit of nonce registration before the business transaction begins.
    4. Binding of nonce to the verified identity_id (Firebase UID or worker ID).
    5. Safe cleanup based on expires_at.
    """

    def __init__(self, db_url: Optional[str] = None, table_name: str = "app_auth.consumed_nonces"):
        self._db_url = db_url or settings.APP_DATABASE_URL or settings.DATABASE_URL
        self._table_name = table_name
        self._engine = None
        self._session_factory = None

    def _get_engine(self):
        if self._engine is None:
            # Create a dedicated, non-pooled or isolated engine for independent commits
            self._engine = create_engine(self._db_url, pool_pre_ping=True)
            self._session_factory = sessionmaker(bind=self._engine, autocommit=False, autoflush=False)
        return self._engine

    @staticmethod
    def generate_nonce() -> str:
        """Generates a cryptographically secure 128-bit (32 hex character) nonce."""
        return secrets.token_hex(16)

    @staticmethod
    def calculate_expiry(ttl_minutes: int = ASSERTION_MAX_TTL_MINUTES) -> datetime:
        """
        Calculates UTC expiration timestamp bounded to max 5 minutes from now.
        """
        bounded_ttl = min(ttl_minutes, ASSERTION_MAX_TTL_MINUTES)
        return datetime.now(timezone.utc) + timedelta(minutes=bounded_ttl)

    def register_nonce(
        self,
        nonce: str,
        identity_id: str,
        expires_at: datetime,
        custom_engine=None
    ) -> bool:
        """
        Registers a fresh nonce bound to identity_id on an independent, dedicated connection.
        Commits immediately so that the registration persists even if the business
        transaction subsequently rolls back.
        
        Raises NonceRegistrationError if a duplicate nonce is detected or registration fails.
        """
        if not nonce or not identity_id:
            raise NonceRegistrationError("Nonce and identity_id are required.")

        now_utc = datetime.now(timezone.utc)
        if expires_at <= now_utc:
            raise NonceRegistrationError("expires_at must be in the future.")

        # Enforce max 5 minutes TTL
        if expires_at > now_utc + timedelta(minutes=ASSERTION_MAX_TTL_MINUTES, seconds=5):
            raise NonceRegistrationError(f"Assertion TTL cannot exceed {ASSERTION_MAX_TTL_MINUTES} minutes.")

        engine = custom_engine or self._get_engine()

        # Connect and commit independently
        with engine.connect() as conn:
            try:
                # Use raw SQL with parameter binding matching app_auth.consumed_nonces
                stmt = text(f"""
                    INSERT INTO {self._table_name} (nonce, identity_id, consumed_at, expires_at)
                    VALUES (:nonce, :identity_id, :consumed_at, :expires_at)
                """)
                conn.execute(
                    stmt,
                    {
                        "nonce": nonce,
                        "identity_id": identity_id,
                        "consumed_at": now_utc,
                        "expires_at": expires_at
                    }
                )
                conn.commit()
                return True
            except IntegrityError as e:
                conn.rollback()
                raise NonceRegistrationError(f"Duplicate nonce registration rejected for {nonce}: {e}")
            except Exception as e:
                conn.rollback()
                raise NonceRegistrationError(f"Failed to register nonce: {e}")

    def cleanup_expired_nonces(self, custom_engine=None) -> int:
        """
        Purges expired nonces strictly past the retention window:
        expires_at < clock_timestamp() - INTERVAL '10 minutes'.
        Returns count of purged records.
        """
        engine = custom_engine or self._get_engine()
        threshold = datetime.now(timezone.utc) - timedelta(minutes=NONCE_CLEANUP_RETENTION_MINUTES)
        with engine.connect() as conn:
            stmt = text(f"""
                DELETE FROM {self._table_name}
                WHERE expires_at < :threshold
            """)
            result = conn.execute(stmt, {"threshold": threshold})
            conn.commit()
            return result.rowcount


# Default global instance
nonce_manager = NonceManager()
