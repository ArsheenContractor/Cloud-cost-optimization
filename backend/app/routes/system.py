import time
from typing import List
from fastapi import APIRouter, Depends, HTTPException, status, BackgroundTasks
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field

from app.database import get_db
from app.models import SystemEvent
from app.schemas import SystemEventResponse
from app.services.event_service import log_system_event
from app.services.scheduler import progress_tracker, scheduler_service, run_pipeline_sync

router = APIRouter(prefix="/system", tags=["System Orchestrator"])

class SchedulerUpdateRequest(BaseModel):
    enabled: bool
    interval_seconds: int = Field(..., ge=10, le=3600, description="Interval in seconds (10 to 3600)")

@router.post("/orchestrate", status_code=status.HTTP_202_ACCEPTED)
def orchestrate_workflow(background_tasks: BackgroundTasks):
    """
    Coordinates and executes the complete system workflow asynchronously in the background:
    Telemetry Sync -> Preprocessing -> Rule Engine -> AI Analytics -> Decision Engine -> Policy Engine -> ROI Refresh.
    """
    if progress_tracker.status == "running":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Pipeline orchestration is already in progress."
        )
    background_tasks.add_task(run_pipeline_sync)
    return {
        "status": "running",
        "message": "System orchestration pipeline started successfully."
    }

@router.get("/progress", status_code=status.HTTP_200_OK)
def get_pipeline_progress():
    """
    Exposes the current state of the orchestration pipeline including stage-level timings and percentages.
    """
    return {
        "status": progress_tracker.status,
        "current_stage": progress_tracker.current_stage,
        "percentage": progress_tracker.percentage,
        "error": progress_tracker.error,
        "timings": progress_tracker.timings,
        "total_duration_ms": progress_tracker.total_duration_ms,
        "last_run_timestamp": progress_tracker.last_run_timestamp,
        "last_run_status": progress_tracker.last_run_status,
        "last_run_duration_ms": progress_tracker.last_run_duration_ms,
        "completed_stages": getattr(progress_tracker, "completed_stages", []),
        "skipped_stages": getattr(progress_tracker, "skipped_stages", []),
        "failed_stage": getattr(progress_tracker, "failed_stage", None),
        "percentage_at_failure": getattr(progress_tracker, "percentage_at_failure", None),
        "error_message": getattr(progress_tracker, "error_message", None),
        "warnings": getattr(progress_tracker, "warnings", []),
        "stage_statuses": getattr(progress_tracker, "stage_statuses", {})
    }

@router.get("/scheduler", status_code=status.HTTP_200_OK)
def get_scheduler_status():
    """
    Retrieves the automatic sync scheduler configuration and state.
    """
    return {
        "enabled": scheduler_service.enabled,
        "interval_seconds": scheduler_service.interval_seconds,
        "is_running": scheduler_service._loop_running
    }

@router.post("/scheduler", status_code=status.HTTP_200_OK)
async def update_scheduler_settings(req: SchedulerUpdateRequest):
    """
    Dynamically configures and toggles the automatic sync background scheduler.
    """
    if req.interval_seconds < 10 or req.interval_seconds > 3600:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Scheduler interval must be between 10 and 3600 seconds."
        )
    
    scheduler_service.update_settings(req.enabled, req.interval_seconds)
    
    return {
        "message": "Scheduler settings updated successfully.",
        "enabled": scheduler_service.enabled,
        "interval_seconds": scheduler_service.interval_seconds
    }



@router.get("/events", response_model=List[SystemEventResponse], status_code=status.HTTP_200_OK)
def read_system_events(limit: int = 50, db: Session = Depends(get_db)):
    """
    Retrieves recent database-backed system events.
    """
    try:
        # Seed system events if the table is completely empty
        seed_needed = db.query(SystemEvent).first() is None
        if seed_needed:
            db.add_all([
                SystemEvent(engine="SYSTEM", status="SUCCESS", message="FastAPI Backend Connection Verified (Health: OK)"),
                SystemEvent(engine="SYSTEM", status="INFO", message="PostgreSQL database initialized and connected.")
            ])
            db.commit()

        events = db.query(SystemEvent).order_by(SystemEvent.timestamp.desc()).limit(limit).all()
        return events
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Database query failure: {str(e)}"
        )

