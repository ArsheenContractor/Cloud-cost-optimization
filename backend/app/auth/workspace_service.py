from datetime import datetime
from typing import Optional
from sqlalchemy.orm import Session
from sqlalchemy import text
from fastapi import HTTPException, status

from app.models import AuthorizedUser, Workspace
from app.auth.assertion_signer import assertion_signer
from app.auth.nonce_manager import nonce_manager, NonceRegistrationError
from app.config import settings


class WorkspaceService:
    """
    Coordinates workspace operations according to the frozen Stage 1 & 2 design:
    1. Delegates workspace creation strictly to the database function
       `app_auth.bootstrap_user_and_workspace` to maintain database-level invariants.
    2. Enforces deterministic workspace IDs: ws_<hex(sha256(uid))[:16]>.
    3. Guarantees normal bootstrap never grants AWS authorization.
    4. Validates server-side workspace ownership: workspaces.owner_uid == user.uid.
    5. Prevents cross-workspace data access and rejects conflicting UID bindings.
    """

    @staticmethod
    def bootstrap_user_workspace(
        db: Session,
        uid: str,
        email: str
    ) -> str:
        """
        Executes the two-phase cryptographic bootstrap procedure:
        - Generates fresh single-use nonce and 5-minute expiry.
        - Durably registers the nonce on an independent committed connection.
        - Generates HMAC-SHA256 signature for BOOTSTRAP payload.
        - Calls PostgreSQL app_auth.bootstrap_user_and_workspace.
        - Validates that the returned workspace belongs to this user.
        """
        if not uid or not email:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="UID and email are required for workspace bootstrap."
            )

        # 1. Server-side conflict check: reject conflicting UID binding
        existing_by_email = db.query(AuthorizedUser).filter(
            AuthorizedUser.email == email
        ).first()

        if existing_by_email and existing_by_email.uid and existing_by_email.uid != uid:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Identity Conflict: Account '{email}' is already bound to another Firebase UID."
            )

        # 2. Check if user already has an active workspace
        existing_user = db.query(AuthorizedUser).filter(
            AuthorizedUser.uid == uid
        ).first()

        if existing_user and existing_user.active_workspace_id:
            # Validate ownership server-side before returning
            ws = db.query(Workspace).filter(
                Workspace.id == existing_user.active_workspace_id
            ).first()

            if ws:
                if ws.owner_uid != uid:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Workspace ownership mismatch: You do not own this workspace."
                    )
                return ws.id

        # 3. Two-phase cryptographic assertion for database bootstrap
        nonce = nonce_manager.generate_nonce()
        exp = nonce_manager.calculate_expiry(ttl_minutes=5)

        try:
            # Independent committed registration
            nonce_manager.register_nonce(
                nonce=nonce,
                identity_id=uid,
                expires_at=exp
            )
        except NonceRegistrationError as e:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"Replay guard rejected bootstrap: {e}"
            )

        # Generate HMAC-SHA256 assertion signature
        sig = assertion_signer.sign_bootstrap(
            uid=uid,
            email=email,
            exp=exp,
            nonce=nonce
        )

        # 4. Invoke database function app_auth.bootstrap_user_and_workspace
        try:
            result = db.execute(
                text("""
                    SELECT app_auth.bootstrap_user_and_workspace(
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
            return str(result)
        except Exception as e:
            db.rollback()
            error_str = str(e)
            if "23505" in error_str or "Conflicting UID" in error_str:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Identity Conflict: {error_str}"
                )
            if "28000" in error_str:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail=f"Authentication error during bootstrap: {error_str}"
                )
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to bootstrap user workspace: {error_str}"
            )

    @staticmethod
    def get_user_workspace(
        db: Session,
        current_user: AuthorizedUser,
        requested_workspace_id: Optional[str] = None
    ) -> Workspace:
        """
        Retrieves the workspace metadata for the current user.
        Enforces strict server-side validation:
        - If requested_workspace_id is provided, it MUST match the user's active_workspace_id.
        - The workspace record MUST exist and workspaces.owner_uid MUST equal current_user.uid.
        - Users cannot access another user's workspace by passing another ID.
        """
        if not current_user.active_workspace_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No active workspace found for this user. Please bootstrap first."
            )

        target_ws_id = current_user.active_workspace_id

        # If caller explicitly asked for a specific workspace, verify it is their own
        if requested_workspace_id and requested_workspace_id != target_ws_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access Denied: You do not have permission to access the requested workspace."
            )

        workspace = db.query(Workspace).filter(Workspace.id == target_ws_id).first()

        if not workspace:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Workspace '{target_ws_id}' not found."
            )

        # Server-side ownership invariant
        if workspace.owner_uid != current_user.uid:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Security Violation: Workspace ownership mismatch detected."
            )

        return workspace


workspace_service = WorkspaceService()

