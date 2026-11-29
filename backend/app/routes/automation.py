from fastapi import APIRouter, Depends, Query, HTTPException, status
from sqlalchemy.orm import Session
from typing import List, Optional
from datetime import datetime, timezone, timedelta

from app.database import get_db
from app.models import AutomationAuditLog, OptimizationDecision, CloudResource
from app.schemas import AutomationAuditLogResponse
from app.services.event_service import log_system_event
from app.automation import (
    execute_instance_start,
    execute_instance_stop,
    calculate_roi_aggregates,
    run_roi_simulation
)

router = APIRouter(tags=["Automation & ROI Engine"])

@router.post("/automation/start", status_code=status.HTTP_200_OK)
def trigger_start_action(
    instance_id: str = Query(..., description="EC2 instance ID to start"),
    operator: str = Query("Operator", description="Operator execution trigger"),
    db: Session = Depends(get_db)
):
    """
    Triggers an EC2 instance start operation.
    Validates that the stop/start recommendation is approved by compliance policies beforehand.
    """
    result = execute_instance_start(instance_id, operator, db, "MANUAL")
    if result["status"] == "BLOCKED":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Action Blocked: {result['reason']}"
        )
    elif result["status"] == "FAILED":
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Execution Failed: {result['reason']}"
        )
    return result

@router.post("/automation/stop", status_code=status.HTTP_200_OK)
def trigger_stop_action(
    instance_id: str = Query(..., description="EC2 instance ID to stop"),
    operator: str = Query("Operator", description="Operator execution trigger"),
    db: Session = Depends(get_db)
):
    """
    Triggers an EC2 instance stop operation.
    Validates that the optimization stop recommendation is approved by compliance policies beforehand.
    """
    result = execute_instance_stop(instance_id, operator, db, "MANUAL")
    if result["status"] == "BLOCKED":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Action Blocked: {result['reason']}"
        )
    elif result["status"] == "FAILED":
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Execution Failed: {result['reason']}"
        )
    return result

@router.get("/roi", status_code=status.HTTP_200_OK)
def get_roi_analytics(
    resize_factor: Optional[float] = Query(None, description="Simulated resize downscale savings percentage"),
    coverage: Optional[float] = Query(None, description="Simulated governance compliance coverage percentage"),
    dev_hours: Optional[float] = Query(None, description="Simulated dev instance active daily hours"),
    db: Session = Depends(get_db)
):
    """
    Fetches monthly baseline compute costs, projected compliance savings, realized savings,
    net ROI, and execution success rate. If simulation sliders are active, returns simulated forecasts.
    """
    try:
        # Check if running a custom simulation
        if resize_factor is not None and coverage is not None and dev_hours is not None:
            return run_roi_simulation(resize_factor, coverage, dev_hours, db)
        
        return calculate_roi_aggregates(db)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to calculate ROI aggregates: {str(e)}"
        )

@router.get("/audit", response_model=List[AutomationAuditLogResponse])
def get_audit_trail(db: Session = Depends(get_db)):
    """
    Retrieves execution logs for automated and manual optimization actions, ordered by timestamp.
    """
    try:
        logs = db.query(AutomationAuditLog).filter(~AutomationAuditLog.instance_id.like("synth-%")).order_by(AutomationAuditLog.created_at.desc()).all()
        return logs
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to retrieve audit log trail: {str(e)}"
        )


@router.get("/automation/scheduled", status_code=status.HTTP_200_OK)
def get_scheduled_automations(db: Session = Depends(get_db)):
    """
    Returns all actively scheduled optimization countdowns and any recent activity change aborts.
    Provides server_time for drift-free frontend countdown timers.
    """
    try:
        now_utc = datetime.now(timezone.utc)
        
        # 1. Actively scheduled decisions
        scheduled_decisions = db.query(OptimizationDecision).filter(
            OptimizationDecision.execution_stage == "SCHEDULED",
            OptimizationDecision.is_active == True,
            ~OptimizationDecision.instance_id.like("synth-%")
        ).all()

        # 2. Recently aborted/blocked activity spikes (within last 24h) for activity delta reporting
        aborted_decisions = db.query(OptimizationDecision).filter(
            OptimizationDecision.execution_stage == "ABORTED_SPIKE",
            OptimizationDecision.is_active == True,
            ~OptimizationDecision.instance_id.like("synth-%")
        ).all()

        # Helper to lookup resource types
        all_ids = [d.instance_id for d in scheduled_decisions + aborted_decisions]
        resources = db.query(CloudResource).filter(CloudResource.resource_id.in_(all_ids)).all() if all_ids else []
        res_map = {r.resource_id: r for r in resources}

        items = []
        for d in scheduled_decisions:
            res = res_map.get(d.instance_id)
            items.append({
                "decision_id": d.id,
                "instance_id": d.instance_id,
                "resource_name": res.resource_name if res else d.instance_id,
                "resource_type": res.resource_type if res else "ec2",
                "decision": d.decision,
                "estimated_monthly_savings": d.estimated_monthly_savings,
                "execution_due_at": d.execution_due_at.isoformat() if d.execution_due_at else None,
                "execution_stage": d.execution_stage,
                "risk_level": d.risk_level,
                "confidence_score": d.confidence_score
            })

        activity_alerts = []
        for d in aborted_decisions:
            res = res_map.get(d.instance_id)
            activity_alerts.append({
                "decision_id": d.id,
                "instance_id": d.instance_id,
                "resource_name": res.resource_name if res else d.instance_id,
                "resource_type": res.resource_type if res else "ec2",
                "decision": d.decision,
                "reason": d.cancellation_reason or "Activity spike detected during countdown verification.",
                "cooldown_until": d.cooldown_until.isoformat() if d.cooldown_until else None,
            })

        return {
            "server_time": now_utc.isoformat(),
            "scheduled_count": len(items),
            "scheduled_items": items,
            "activity_alerts": activity_alerts
        }
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to fetch scheduled automations: {str(e)}"
        )


@router.post("/automation/schedule/{decision_id}/cancel", status_code=status.HTTP_200_OK)
def cancel_scheduled_automation(
    decision_id: int,
    operator: str = Query("Administrator", description="Operator identity who cancelled execution"),
    db: Session = Depends(get_db)
):
    """
    Cancels a scheduled optimization action during its countdown period.
    Marks the decision as CANCELLED and writes an entry to the audit log.
    """
    try:
        decision = db.query(OptimizationDecision).filter(OptimizationDecision.id == decision_id).first()
        if not decision:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Optimization decision {decision_id} not found."
            )
        
        if decision.execution_stage != "SCHEDULED":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot cancel decision with stage '{decision.execution_stage}'. Only 'SCHEDULED' actions can be cancelled."
            )

        decision.execution_stage = "CANCELLED"
        decision.cancellation_reason = f"Execution cancelled by {operator} during countdown."
        decision.execution_due_at = None

        # Write to audit log
        from app.automation.automation_engine import log_audit
        log_audit(
            db=db,
            instance_id=decision.instance_id,
            action=decision.decision,
            status="BLOCKED",
            execution_type="SCHEDULED",
            operator=operator,
            details=f"Scheduled execution cancelled by {operator} via dashboard."
        )

        log_system_event(
            db=db,
            engine="AUTOMATION",
            status="INFO",
            message=f"Scheduled optimization for {decision.instance_id} was cancelled by {operator}."
        )

        db.commit()
        return {
            "status": "success",
            "message": f"Scheduled action for {decision.instance_id} has been cancelled."
        }
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to cancel scheduled automation: {str(e)}"
        )


@router.post("/automation/schedule/{decision_id}/approve", status_code=status.HTTP_200_OK)
def approve_scheduled_automation(
    decision_id: int,
    operator: str = Query("Administrator", description="Operator identity who approved execution"),
    db: Session = Depends(get_db)
):
    """
    Immediately approves and executes a scheduled optimization action without waiting for the timer.
    Runs JIT safety verification, executes the action, updates stage to EXECUTED, and writes to audit log.
    """
    try:
        from app.automation.jit_evaluator import perform_jit_reanalysis
        from app.automation.automation_engine import execute_instance_stop, log_audit

        decision = db.query(OptimizationDecision).filter(OptimizationDecision.id == decision_id).first()
        if not decision:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Optimization decision {decision_id} not found."
            )
        
        if decision.execution_stage != "SCHEDULED":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot approve decision with stage '{decision.execution_stage}'. Only 'SCHEDULED' actions can be approved."
            )

        now_utc = datetime.now(timezone.utc)
        decision.execution_stage = "EXECUTING"
        db.commit()

        jit_result = perform_jit_reanalysis(db, decision)

        if not jit_result["safe"]:
            decision.execution_stage = "ABORTED_SPIKE"
            decision.cancellation_reason = jit_result["reason"]
            decision.cooldown_until = now_utc + timedelta(hours=6)
            decision.execution_due_at = None
            db.commit()

            log_audit(
                db=db,
                instance_id=decision.instance_id,
                action=decision.decision,
                status="BLOCKED",
                execution_type="SCHEDULED",
                operator=operator,
                details=jit_result["reason"]
            )
            log_system_event(
                db=db,
                engine="AUTOMATION",
                status="WARNING",
                message=f"Execution aborted for {decision.instance_id}: {jit_result['reason']}"
            )
            return {
                "status": "aborted",
                "message": f"Execution aborted: {jit_result['reason']}"
            }
        else:
            res = execute_instance_stop(
                instance_id=decision.instance_id,
                operator=operator,
                db=db,
                execution_type="MANUAL"
            )
            if res.get("status") == "SUCCESS":
                decision.execution_stage = "EXECUTED"
                decision.is_active = False
                decision.cancellation_reason = None
                decision.execution_due_at = None
                db.commit()
                log_system_event(
                    db=db,
                    engine="AUTOMATION",
                    status="SUCCESS",
                    message=f"Action approved and executed successfully for {decision.instance_id} ({decision.decision}) by {operator}."
                )
                return {
                    "status": "success",
                    "message": f"Successfully approved and executed {decision.decision} for {decision.instance_id}!"
                }
            else:
                decision.execution_stage = "FAILED"
                decision.cancellation_reason = res.get("reason", "Execution failed.")
                db.commit()
                return {
                    "status": "failed",
                    "message": res.get("reason", "Execution failed.")
                }
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to approve scheduled automation: {str(e)}"
        )
