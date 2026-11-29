import hmac
from typing import Optional
from sqlalchemy.orm import Session
from sqlalchemy import text
from fastapi import HTTPException, status
from firebase_admin import auth

from app.models import AuthorizedUser, Workspace
from app.auth.assertion_signer import assertion_signer
from app.auth.nonce_manager import nonce_manager, NonceRegistrationError
from app.config import settings


class AdminEnrollmentService:
    """
    Coordinates the controlled enrollment of the designated administrator.
    
    Strict Invariants Enforced:
    1. Only the designated administrator identity ('arsheencontractor26@gmail.com') can be enrolled.
    2. Explicit approval required: Must match backend ADMIN_ENROLLMENT_SECRET using constant-time comparison.
    3. Firebase ID token verification: email must match, and email_verified MUST be True.
    4. Captures the actual cryptographically verified Firebase UID.
    5. Dispatches dedicated ADMIN_ENROLL assertion and nonce to app_auth.enroll_designated_administrator.
    6. Rejects conflicting UID bindings if the admin account is already bound to another UID.
    7. Verifies final user and workspace state (is_aws_authorized = True, active_workspace_id = ws_primary_finops).
    8. Once enrolled, subsequent authentication uses the already-bound Firebase UID; normal login cannot repeat or bypass enrollment.
    """

    @staticmethod
    def verify_firebase_admin_token(id_token: str) -> dict:
        """
        Cryptographically verifies the Firebase ID token and validates
        that email matches the designated administrator with email_verified=True.
        """
        if not id_token:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication failed: Firebase ID token is required for administrator enrollment.",
                headers={"WWW-Authenticate": "Bearer"},
            )

        try:
            decoded_token = auth.verify_id_token(id_token)
        except auth.ExpiredIdTokenError:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication failed: Firebase ID token has expired.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        except auth.InvalidIdTokenError:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication failed: Firebase ID token is invalid.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        except Exception as e:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"Authentication failed: {str(e)}",
                headers={"WWW-Authenticate": "Bearer"},
            )

        uid = decoded_token.get("uid")
        email = decoded_token.get("email")
        email_verified = decoded_token.get("email_verified", False)

        if not uid or not email:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication failed: Token missing canonical UID or email.",
                headers={"WWW-Authenticate": "Bearer"},
            )

        # Invariant 1: Designated administrator email check
        if email.strip().lower() != settings.DESIGNATED_ADMIN_EMAIL.strip().lower():
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Enrollment Rejected: Account '{email}' is not the designated platform administrator.",
            )

        # Invariant 2: Explicit email verification check
        if not email_verified:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Enrollment Rejected: Designated administrator email must be verified in Firebase.",
            )

        return {
            "uid": uid,
            "email": email.strip().lower(),
            "email_verified": email_verified
        }

    @classmethod
    def _assert_session_context(cls, db: Session, uid: str) -> None:
        """
        Generates and registers a fresh SESSION assertion, then calls
        app_auth.assert_session_context on the current database session
        to set app.session_uid for RLS policy enforcement.
        """
        session_nonce = nonce_manager.generate_nonce()
        session_exp = nonce_manager.calculate_expiry(ttl_minutes=5)
        try:
            nonce_manager.register_nonce(
                nonce=session_nonce,
                identity_id=uid,
                expires_at=session_exp
            )
        except NonceRegistrationError as e:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"Replay guard rejected session context assertion: {e}"
            )

        session_sig = assertion_signer.sign_session_context(
            uid=uid,
            exp=session_exp,
            nonce=session_nonce
        )

        res = db.execute(
            text("""
                SELECT app_auth.assert_session_context(
                    :uid, :exp, :nonce, :sig
                )
            """),
            {
                "uid": uid,
                "exp": session_exp,
                "nonce": session_nonce,
                "sig": session_sig
            }
        ).scalar()

        if not res:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Database rejected session context assertion for administrator verification."
            )

    @classmethod
    def enroll_administrator(
        cls,
        db: Session,
        id_token: str,
        approval_secret: str
    ) -> dict:
        """
        Executes controlled administrator enrollment with explicit approval.
        """
        # 1. Enforce explicit approval secret (mandatory, non-empty, fail-closed)
        configured_secret = (settings.ADMIN_ENROLLMENT_SECRET or "").strip()
        provided_secret = (approval_secret or "").strip()

        if not configured_secret or not provided_secret:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Administrator enrollment is disabled or unapproved on this instance.",
            )

        if not hmac.compare_digest(configured_secret, provided_secret):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Administrator enrollment failed: Invalid approval secret.",
            )

        # 2. Cryptographically verify Firebase token and designated identity
        token_data = cls.verify_firebase_admin_token(id_token)
        uid = token_data["uid"]
        email = token_data["email"]

        # Establish authenticated session context on db so RLS allows reading admin/workspace state
        cls._assert_session_context(db, uid)

        # 3. Server-side pre-state verification
        existing_user = db.query(AuthorizedUser).filter(
            AuthorizedUser.email == email
        ).first()

        if existing_user and existing_user.uid:
            if existing_user.uid != uid:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Admin Enrollment Conflict: Designated admin account is already bound to UID '{existing_user.uid}', cannot re-enroll with '{uid}'.",
                )
            # Already enrolled with this exact UID: verify complete state including primary workspace ownership
            if existing_user.is_aws_authorized and existing_user.active_workspace_id == settings.PRIMARY_WORKSPACE_ID:
                existing_ws = db.query(Workspace).filter(
                    Workspace.id == settings.PRIMARY_WORKSPACE_ID
                ).first()

                if not existing_ws or existing_ws.owner_uid != uid:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="Primary Workspace Conflict: Existing primary workspace ownership does not match administrator UID.",
                    )

                return {
                    "workspace_id": settings.PRIMARY_WORKSPACE_ID,
                    "uid": uid,
                    "email": email,
                    "is_aws_authorized": True,
                    "status": "Already Enrolled"
                }

        # 4. Two-phase cryptographic assertion for ADMIN_ENROLL
        nonce = nonce_manager.generate_nonce()
        exp = nonce_manager.calculate_expiry(ttl_minutes=5)

        try:
            nonce_manager.register_nonce(
                nonce=nonce,
                identity_id=uid,
                expires_at=exp
            )
        except NonceRegistrationError as e:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"Replay guard rejected admin enrollment: {e}"
            )

        sig = assertion_signer.sign_admin_enroll(
            uid=uid,
            email=email,
            exp=exp,
            nonce=nonce
        )

        # 5. Call PostgreSQL app_auth.enroll_designated_administrator
        try:
            result = db.execute(
                text("""
                    SELECT app_auth.enroll_designated_administrator(
                        :uid, :email, :exp, :nonce, :sig
                    )
                """),
                {
                    "uid": uid,
                    "email": email,
                    "exp": exp,
                    "nonce": nonce,
                    "sig": sig
                }
            ).scalar()

            db.commit()
            assigned_ws = str(result)
        except Exception as e:
            db.rollback()
            error_str = str(e)
            if "23505" in error_str or "Conflict" in error_str:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Enrollment Conflict: {error_str}"
                )
            if "28000" in error_str:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Authorization rejected by database: {error_str}"
                )
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to execute administrator enrollment: {error_str}"
            )

        # 6. Post-enrollment state verification under RLS
        # Commit ended the previous transaction and reset transaction-local GUCs.
        # Establish a fresh session context with a separate session nonce for verification.
        cls._assert_session_context(db, uid)

        db.expire_all()
        verified_user = db.query(AuthorizedUser).filter(
            AuthorizedUser.uid == uid,
            AuthorizedUser.email == email
        ).first()

        if not verified_user or not verified_user.is_aws_authorized or verified_user.active_workspace_id != settings.PRIMARY_WORKSPACE_ID:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Post-Enrollment Verification Failed: User record did not reflect expected AWS authorization and primary workspace.",
            )

        verified_ws = db.query(Workspace).filter(
            Workspace.id == settings.PRIMARY_WORKSPACE_ID
        ).first()

        if not verified_ws or verified_ws.owner_uid != uid:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Post-Enrollment Verification Failed: Primary workspace ownership did not match verified admin UID.",
            )

        return {
            "workspace_id": assigned_ws,
            "uid": uid,
            "email": email,
            "is_aws_authorized": True,
            "status": "Enrolled Successfully"
        }


admin_enrollment_service = AdminEnrollmentService()

