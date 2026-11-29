from fastapi import APIRouter, Depends, Query, HTTPException, status
from sqlalchemy.orm import Session
from typing import List, Optional

from app.database import get_db
from app.models import OptimizationDecision, EC2Instance
from app.schemas import OptimizationDecisionResponse
from app.decision import generate_remediation_decisions

router = APIRouter(prefix="/decision", tags=["Decision Engine"])

@router.get("", response_model=None)
def get_decisions(
    is_active: bool = Query(True, description="Filter for active decisions"),
    decision_type: Optional[str] = Query(None, alias="decision", description="Filter by decision type"),
    include_alternatives: bool = Query(False, description="Include alternative (non-primary) recommendations"),
    include_summary: bool = Query(False, description="Include summary statistics"),
    db: Session = Depends(get_db)
):
    """
    Retrieves optimization decisions stored in the database.
    Decisions are sorted by primary status, priority rank, and decision score/savings.
    """
    try:
        query = db.query(OptimizationDecision).filter(OptimizationDecision.is_active == is_active, ~OptimizationDecision.instance_id.like("synth-%"))
        if is_active:
            query = query.filter(OptimizationDecision.execution_stage != "EXECUTED")
        
        if not include_alternatives:
            query = query.filter(OptimizationDecision.is_primary == True)
            
        if decision_type:
            query = query.filter(OptimizationDecision.decision == decision_type)
            
        decisions = query.order_by(
            OptimizationDecision.is_primary.desc(),
            OptimizationDecision.rank_order.asc(),
            OptimizationDecision.decision_score.desc(),
            OptimizationDecision.estimated_monthly_savings.desc()
        ).all()

        # Dynamically attach compliance_status and operator_status from PolicyEvaluations
        from app.models import PolicyEvaluation
        if decisions:
            evals = db.query(PolicyEvaluation).filter(PolicyEvaluation.decision_id.in_([d.id for d in decisions])).all()
            eval_map = {e.decision_id: e for e in evals}
            for d in decisions:
                ev = eval_map.get(d.id)
                d.compliance_status = ev.status if ev else "Approved"
                d.operator_status = ev.operator_status if ev else "Approved"

        if not include_summary:
            return decisions

        actions = 0
        stop_save = 0.0
        resize_save = 0.0
        critical = 0

        all_active = db.query(OptimizationDecision).filter(
            OptimizationDecision.is_active == True,
            OptimizationDecision.is_primary == True,
            ~OptimizationDecision.instance_id.like("synth-%"),
            OptimizationDecision.execution_stage != "EXECUTED"
        ).all()

        for d in all_active:
            if "Keep" not in d.decision:
                actions += 1
            if d.decision in ['Recommend Stop', 'Recommend Delete Bucket', 'Recommend Delete Function']:
                stop_save += d.estimated_monthly_savings
            if d.decision in ['Recommend Resize', 'Recommend Memory Downscale', 'Recommend Glacier Transition']:
                resize_save += d.estimated_monthly_savings
            if d.rank_priority == 1:
                critical += 1

        summary = {
            "total_actions": actions,
            "stop_savings": round(stop_save, 2),
            "resize_savings": round(resize_save, 2),
            "critical_count": critical
        }

        return {
            "decisions": decisions,
            "summary": summary
        }
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to fetch decisions: {str(e)}"
        )

@router.post("/evaluate", status_code=status.HTTP_200_OK)
def trigger_decision_evaluation(db: Session = Depends(get_db)):
    """
    Runs the Decision Engine matrix calculations combining Rule candidates
    and AI analytics stats to generate updated remediation decisions.
    """
    try:
        result = generate_remediation_decisions(db)
        return result
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to execute Decision Engine: {str(e)}"
        )
