from sqlalchemy.orm import Session
from sqlalchemy import text
from app.models import SystemEvent
from app.auth.assertion_signer import assertion_signer
from app.auth.nonce_manager import nonce_manager, NonceRegistrationError


def ensure_worker_context_if_needed(db: Session, worker_id: str = "scheduler_worker") -> None:
    """
    If running as cloud_worker_user and current_workspace_id() is unset,
    asserts worker context to satisfy RLS policy on system_events.
    """
    try:
        ws = db.execute(text("SELECT public.current_workspace_id()")).scalar()
        if ws:
            return
        
        session_user = db.execute(text("SELECT SESSION_USER")).scalar()
        if session_user != "cloud_worker_user":
            return

        nonce = nonce_manager.generate_nonce()
        exp = nonce_manager.calculate_expiry(ttl_minutes=15)
        nonce_manager.register_nonce(nonce=nonce, identity_id=worker_id, expires_at=exp)
        sig = assertion_signer.sign_worker_context(worker_id=worker_id, exp=exp, nonce=nonce)

        db.execute(
            text("SELECT app_auth.assert_worker_context(:worker_id, :exp, :nonce, :sig)"),
            {"worker_id": worker_id, "exp": exp, "nonce": nonce, "sig": sig}
        )
    except Exception:
        pass


def log_system_event(db: Session, engine: str, status: str, message: str) -> SystemEvent:
    """
    Logs a structured system event to the database.
    """
    try:
        ensure_worker_context_if_needed(db)
        event = SystemEvent(engine=engine, status=status, message=message)
        db.add(event)
        db.commit()
        db.refresh(event)
        return event
    except Exception as e:
        try:
            db.rollback()
        except Exception:
            pass
        print(f"Failed to log system event to DB: {e}")
        return None

