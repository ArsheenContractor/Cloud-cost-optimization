from fastapi import APIRouter, Depends, Query, HTTPException, status
from sqlalchemy.orm import Session
from typing import List, Optional
from datetime import datetime, timezone, timedelta

from app.database import get_db
from app.models import Policy, PolicyEvaluation, OptimizationDecision
from app.schemas import PolicyResponse, PolicyEvaluationResponse
from app.policy import validate_decisions_against_policies

router = APIRouter(prefix="/policy", tags=["Policy Engine"])

@router.get("", response_model=List[PolicyResponse])
def get_policies(db: Session = Depends(get_db)):
    """
    Returns the list of active organization policies stored in the database.
    """
    try:
        policies = db.query(Policy).filter(Policy.is_enabled == True).all()
        return policies
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to fetch policies: {str(e)}"
        )

@router.get("/evaluations", response_model=List[PolicyEvaluationResponse])
def get_policy_evaluations(
    status_filter: Optional[str] = Query(None, alias="status", description="Filter evaluations by status"),
    db: Session = Depends(get_db)
):
    """
    Retrieves policy evaluations for decisions.
    """
    try:
        from app.models import OptimizationDecision
        query = db.query(PolicyEvaluation).join(OptimizationDecision).filter(~OptimizationDecision.instance_id.like("synth-%"))
        
        evals = query.order_by(PolicyEvaluation.created_at.desc()).all()
        
        # Map DB model instances to responses
        mapped_evals = []
        for ev in evals:
            # Apply status filtering if specified
            if status_filter:
                target = status_filter.lower()
                if target in ["pending approval", "pending"]:
                    if ev.operator_status != "Pending":
                        continue
                elif target == "blocked":
                    if ev.status != "Blocked":
                        continue
                elif target == "approved":
                    if ev.operator_status != "Approved" and ev.status != "Approved":
                        continue
                elif target == "rejected":
                    if ev.operator_status != "Rejected":
                        continue
                elif ev.status.lower() != target and ev.operator_status.lower() != target:
                    continue
            
            mapped_evals.append(PolicyEvaluationResponse(
                id=ev.id,
                decision_id=ev.decision_id,
                policy_id=ev.policy_id,
                status=ev.status,  # Keep original compliance status in status field for compatibility
                compliance_status=ev.status,
                operator_status=ev.operator_status,
                reason=ev.reason,  # Return clean database reason
                reviewed_by=ev.reviewed_by,
                updated_at=ev.updated_at,
                created_at=ev.created_at,
                decision_details=ev.decision_details
            ))
            
        return mapped_evals
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to fetch policy evaluations: {str(e)}"
        )


@router.post("/validate", status_code=status.HTTP_200_OK)
def trigger_policy_validation(db: Session = Depends(get_db)):
    """
    Validates active recommendations against compliance and governance policies.
    """
    try:
        result = validate_decisions_against_policies(db)
        return result
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to run policy evaluations: {str(e)}"
        )


@router.post("/evaluations/{evaluation_id}/approve", status_code=status.HTTP_200_OK)
def approve_evaluation(evaluation_id: int, db: Session = Depends(get_db)):
    """
    Operator override to approve a recommendation.
    """
    try:
        eval_record = db.query(PolicyEvaluation).filter(PolicyEvaluation.id == evaluation_id).first()
        if not eval_record:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Policy evaluation {evaluation_id} not found."
            )
        if eval_record.status == "Blocked":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot approve evaluation {evaluation_id} with status '{eval_record.status}'. Only evaluations in 'Pending Approval' status can be approved."
            )
        if eval_record.operator_status != "Pending":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot approve evaluation {evaluation_id} with operator_status '{eval_record.operator_status}'. Only evaluations in 'Pending' operator status can be approved."
            )
        eval_record.operator_status = "Approved"
        eval_record.status = "Approved"
        eval_record.reason = "Manually approved by Operator review."
        eval_record.reviewed_by = "Operator"

        # Transition decision to SCHEDULED with countdown for automated execution
        decision = db.query(OptimizationDecision).filter(OptimizationDecision.id == eval_record.decision_id).first()
        if decision and decision.decision not in ["Recommend Keep Running", "Recommend Keep Standard", "Recommend Keep Current"]:
            now_utc = datetime.now(timezone.utc)
            decision.execution_stage = "SCHEDULED"
            decision.execution_due_at = now_utc + timedelta(hours=3)
            decision.cancellation_reason = None

        db.commit()

        # Hook to Intelligent Learning Layer
        from app.ml.learning.feedback_logger import FeedbackLogger
        FeedbackLogger.transition_outcome(
            db=db,
            decision_id=eval_record.decision_id,
            outcome="Accepted",
            reason_code="OPERATOR_APPROVED",
            reason_details="Manually approved by Operator"
        )

        return {"status": "success", "message": f"Recommendation {evaluation_id} approved by Operator."}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to approve evaluation: {str(e)}"
        )


@router.post("/evaluations/{evaluation_id}/reject", status_code=status.HTTP_200_OK)
def reject_evaluation(evaluation_id: int, db: Session = Depends(get_db)):
    """
    Operator override to reject a recommendation.
    """
    try:
        eval_record = db.query(PolicyEvaluation).filter(PolicyEvaluation.id == evaluation_id).first()
        if not eval_record:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Policy evaluation {evaluation_id} not found."
            )
        if eval_record.status == "Blocked":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot reject evaluation {evaluation_id} with status '{eval_record.status}'. Only evaluations in 'Pending Approval' status can be rejected."
            )
        if eval_record.operator_status != "Pending":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot reject evaluation {evaluation_id} with operator_status '{eval_record.operator_status}'. Only evaluations in 'Pending' operator status can be rejected."
            )
        eval_record.operator_status = "Rejected"
        eval_record.status = "Rejected"
        eval_record.reason = "Manually rejected by Operator review."
        eval_record.reviewed_by = "Operator"

        decision = db.query(OptimizationDecision).filter(OptimizationDecision.id == eval_record.decision_id).first()
        if decision:
            decision.execution_stage = "CANCELLED"
            decision.cancellation_reason = "Rejected by Operator during policy review."
            decision.execution_due_at = None

        db.commit()

        # Hook to Intelligent Learning Layer
        from app.ml.learning.feedback_logger import FeedbackLogger
        FeedbackLogger.transition_outcome(
            db=db,
            decision_id=eval_record.decision_id,
            outcome="Rejected",
            reason_code="OPERATOR_REJECTED",
            reason_details="Manually rejected by Operator"
        )

        return {"status": "success", "message": f"Recommendation {evaluation_id} rejected by Operator."}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to reject evaluation: {str(e)}"
        )
