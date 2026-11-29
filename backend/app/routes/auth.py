from fastapi import APIRouter, Depends, Query, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from typing import Optional

from app.auth.dependencies import get_current_user
from app.database import get_db
from app.models import AuthorizedUser
from app.schemas import (
    AuthorizedUserResponse,
    BootstrapResponse,
    WorkspaceResponse,
    AdminEnrollRequest,
    AdminEnrollResponse,
)
from app.auth.workspace_service import workspace_service
from app.auth.admin_enrollment_service import admin_enrollment_service

security_bearer = HTTPBearer()

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.get("/me", response_model=AuthorizedUserResponse)
def read_current_user(current_user: AuthorizedUser = Depends(get_current_user)):
    """
    Retrieve details of the currently authenticated and authorized user.
    If the user's token is invalid or the user is not in the authorized list,
    FastAPI will automatically return 401 or 403 based on get_current_user dependencies.
    """
    return current_user


@router.post("/bootstrap", response_model=BootstrapResponse)
def bootstrap_user(
    current_user: AuthorizedUser = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Bootstraps the authenticated user and provisions their personal workspace.
    - Uses the database function app_auth.bootstrap_user_and_workspace.
    - Creates exactly one personal workspace per Firebase UID.
    - Normal bootstrap NEVER grants AWS authorization (is_aws_authorized is False).
    - If called repeatedly, safely returns the existing personal workspace.
    """
    if not current_user.uid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Authenticated user must have a verified Firebase UID."
        )

    workspace_id = workspace_service.bootstrap_user_workspace(
        db=db,
        uid=current_user.uid,
        email=current_user.email
    )

    # Refresh current_user to pick up the updated active_workspace_id
    db.refresh(current_user)

    return BootstrapResponse(
        workspace_id=workspace_id,
        uid=current_user.uid,
        email=current_user.email,
        is_aws_authorized=current_user.is_aws_authorized
    )


@router.get("/workspace", response_model=WorkspaceResponse)
def get_workspace_metadata(
    workspace_id: Optional[str] = Query(None, description="Optional workspace ID to query; must match active workspace."),
    current_user: AuthorizedUser = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Retrieves metadata for the active workspace of the authenticated user.
    - Server-side validates that workspaces.owner_uid == current_user.uid.
    - If a caller supplies another user's workspace_id, access is strictly denied (403).
    """
    return workspace_service.get_user_workspace(
        db=db,
        current_user=current_user,
        requested_workspace_id=workspace_id
    )


@router.post("/enroll-admin", response_model=AdminEnrollResponse)
def enroll_designated_administrator(
    request: AdminEnrollRequest,
    credentials: HTTPAuthorizationCredentials = Depends(security_bearer),
    db: Session = Depends(get_db)
):
    """
    Dedicated, controlled endpoint for enrolling the designated platform administrator.
    - Explicit approval required via request.approval_secret.
    - Verifies Bearer token directly with Firebase Admin SDK.
    - Rejects any email other than 'arsheencontractor26@gmail.com'.
    - Rejects unverified email accounts.
    - Captures verified Firebase UID and establishes ws_primary_finops with is_aws_authorized = True.
    - Reject conflicting UID bindings.
    """
    token = credentials.credentials
    result = admin_enrollment_service.enroll_administrator(
        db=db,
        id_token=token,
        approval_secret=request.approval_secret
    )
    return AdminEnrollResponse(**result)


