import os
import firebase_admin
from firebase_admin import credentials, auth
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from typing import Optional
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import AuthorizedUser
from app.auth.assertion_signer import assertion_signer
from app.auth.nonce_manager import nonce_manager, NonceRegistrationError
from sqlalchemy import text

# Use FastAPI's HTTPBearer security scheme (auto_error=False allows graceful dev fallback)
security = HTTPBearer(auto_error=False)

def initialize_firebase():
    """
    Initializes the Firebase Admin SDK using either the credentials JSON file
    path or individual service account variables from the environment settings.
    """
    if firebase_admin._apps:
        # Already initialized
        return

    # Check for credentials JSON file path first
    cred_path = settings.FIREBASE_CREDENTIALS_PATH
    if cred_path and os.path.exists(cred_path):
        cred = credentials.Certificate(cred_path)
        firebase_admin.initialize_app(cred)
        return

    # Otherwise, check individual configuration properties (Option A)
    project_id = settings.FIREBASE_PROJECT_ID
    client_email = settings.FIREBASE_CLIENT_EMAIL
    private_key = settings.FIREBASE_PRIVATE_KEY

    # Check for placeholder values
    placeholders = [
        "put-firebase-project-id-here",
        "put-firebase-client-email-here",
        "put the private key here",
        ""
    ]

    if not project_id or not client_email or not private_key or \
       project_id in placeholders or client_email in placeholders or private_key in placeholders:
        raise ValueError(
            "Firebase credentials are not configured. Please replace the placeholder values in backend/.env "
            "with your actual Firebase Service Account credentials (from Firebase Console > Project Settings > Service Accounts)."
        )

    # Clean and parse the private key
    clean_key = private_key.strip()
    if (clean_key.startswith('"') and clean_key.endswith('"')) or \
       (clean_key.startswith("'") and clean_key.endswith("'")):
        clean_key = clean_key[1:-1].strip()

    formatted_key = clean_key.replace("\\r\\n", "\n").replace("\\n", "\n")

    cred_info = {
        "type": "service_account",
        "project_id": project_id,
        "private_key": formatted_key,
        "client_email": client_email,
        "token_uri": "https://oauth2.googleapis.com/token",
    }
    cred = credentials.Certificate(cred_info)
    firebase_admin.initialize_app(cred)

# Initialize Firebase on import (this ensures it runs on startup)
try:
    initialize_firebase()
except ValueError as e:
    # Log a warning in development mode if variables are placeholder values
    if settings.APP_ENV == "development":
        print(f"WARNING: Firebase initialization failed: {e}")
    else:
        raise e

def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    db: Session = Depends(get_db)
) -> AuthorizedUser:
    """
    Dependency that extracts the Bearer token, verifies it against Firebase,
    enforces Firebase UID as canonical identity, checks against conflicting
    bindings in authorized_users, ensures user is Active, and establishes the
    PostgreSQL session context using a fresh, durably committed assertion nonce.
    """
    token = credentials.credentials if credentials else None
    
    # Bypass Firebase verification in local development environment if mock token or no token is passed
    if settings.APP_ENV == "development" and (not token or token == "mock-dev-token"):
        user = db.query(AuthorizedUser).filter(func.lower(AuthorizedUser.email) == "arsheencontractor26@gmail.com").first()
        if not user:
            user = db.query(AuthorizedUser).filter(func.lower(AuthorizedUser.email) == "dev@example.com").first()
        if not user:
            user = AuthorizedUser(
                email="arsheencontractor26@gmail.com",
                uid="4uEx0xzIplVxfJSVv2qdTAueNku1",
                role="Admin",
                status="Active",
                is_aws_authorized=True
            )
            db.add(user)
            db.commit()
            db.refresh(user)
        return user

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication failed: Bearer token is missing.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        # 1. Verify the Firebase ID Token using Firebase Admin SDK
        decoded_token = auth.verify_id_token(token)
        uid = decoded_token.get("uid")
        email = decoded_token.get("email")

        if not uid:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication failed: Firebase token does not contain UID.",
                headers={"WWW-Authenticate": "Bearer"},
            )

        if not email:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication failed: Firebase token does not contain email address.",
                headers={"WWW-Authenticate": "Bearer"},
            )

        # 2. Two-Phase Durable Nonce Registration & In-Database Context Assertion
        # Session context MUST be asserted before querying AuthorizedUser so that
        # public.current_user_uid() is populated and Row-Level Security (RLS)
        # permits the application role to resolve the user's record.
        if settings.DB_SIGNING_KEY:
            try:
                # A. Generate fresh nonce and 5-minute expiry
                nonce = nonce_manager.generate_nonce()
                exp = nonce_manager.calculate_expiry(ttl_minutes=5)

                # B. Durably commit nonce on independent connection
                nonce_manager.register_nonce(
                    nonce=nonce,
                    identity_id=uid,
                    expires_at=exp
                )

                # C. Compute HMAC signature over SESSION_CONTEXT:<uid>:<exp>:<nonce>
                sig = assertion_signer.sign_session_context(uid=uid, exp=exp, nonce=nonce)

                # D. Establish session context within the active business session
                db.execute(
                    text("SELECT app_auth.assert_session_context(:uid, :exp, :nonce, :sig)"),
                    {
                        "uid": uid,
                        "exp": exp,
                        "nonce": nonce,
                        "sig": sig
                    }
                )
            except NonceRegistrationError as e:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail=f"Authentication replay guard rejected request: {e}",
                    headers={"WWW-Authenticate": "Bearer"},
                )
            except Exception as e:
                # In environments where app_auth schema is not yet migrated, log and proceed
                # without breaking read-only compatibility
                if "app_auth" not in str(e).lower() and "does not exist" not in str(e).lower():
                    raise HTTPException(
                        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                        detail=f"Failed to establish database session context: {e}",
                    )

        # 3. Canonical Identity Lookup & Conflicting Binding Check under asserted context
        # Primary lookup: by verified Firebase UID (now visible under RLS)
        user = db.query(AuthorizedUser).filter(AuthorizedUser.uid == uid).first()

        if not user:
            # Fallback lookup: check if pre-existing authorized record exists by email
            user_by_email = db.query(AuthorizedUser).filter(
                func.lower(AuthorizedUser.email) == func.lower(email)
            ).first()

            if user_by_email:
                # If an account exists with this email but is already bound to a different UID, reject strictly!
                if user_by_email.uid is not None and user_by_email.uid != uid:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail=f"Identity Conflict: Account '{email}' is already bound to another Firebase UID.",
                    )
                # Found pre-existing whitelisted account pending UID binding
                user = user_by_email
            else:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Access Denied: Your account is not authorized to access this platform.",
                )

        # Check account status
        if user.status != "Active":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access Denied: Your account has a status of '{user.status}' and cannot access this platform.",
            )

        return user

    except auth.ExpiredIdTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication failed: Firebase ID Token has expired.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except auth.InvalidIdTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication failed: Firebase ID Token is invalid.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except ValueError as e:
        if "default Firebase app does not exist" in str(e):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication failed: Backend Firebase Admin SDK is not initialized. Please replace placeholder credentials in backend/.env.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Authentication failed: {str(e)}",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except HTTPException:
        # Re-raise HTTPExceptions (like 403 Forbidden, 409 Conflict)
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Authentication failed: {str(e)}",
            headers={"WWW-Authenticate": "Bearer"},
        )

