from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from typing import List

from app.database import get_db
from app.models import CloudResource
from app.schemas import CloudResourceResponse

router = APIRouter(prefix="/resources", tags=["AWS Resources"])

@router.get("", response_model=List[CloudResourceResponse])
def read_resources(db: Session = Depends(get_db)):
    """
    Fetch all monitored AWS resources (EC2, S3, Lambda) from the database.
    """
    try:
        from app.decision.scoring_engine import calculate_baseline_cost
        resources = db.query(CloudResource).filter(~CloudResource.resource_id.like("synth-%")).all()
        for r in resources:
            if r.service_metadata is None:
                r.service_metadata = {}
            # Compute baseline monthly cost using standard unified pricing
            r.service_metadata = {**r.service_metadata, "estimated_monthly_cost": calculate_baseline_cost(r, None, db)}
        return resources
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Database query failure: {str(e)}"
        )


@router.get("/{resource_id}", response_model=None)
def read_resource_detail(
    resource_id: str,
    include_history: bool = Query(False, description="Include optimization decision history"),
    db: Session = Depends(get_db)
):
    try:
        resource = db.query(CloudResource).filter(CloudResource.resource_id == resource_id).first()
        if not resource:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Resource {resource_id} not found."
            )
        
        if not include_history:
            return resource

        from app.models import OptimizationDecision, PolicyEvaluation, AutomationAuditLog
        
        decisions = db.query(OptimizationDecision).filter(
            OptimizationDecision.instance_id == resource_id
        ).order_by(OptimizationDecision.created_at.desc()).all()
        
        history = []
        for dec in decisions:
            policy_eval = db.query(PolicyEvaluation).filter(PolicyEvaluation.decision_id == dec.id).first()
            
            audit_log = db.query(AutomationAuditLog).filter(
                AutomationAuditLog.instance_id == resource_id,
                AutomationAuditLog.created_at >= dec.created_at
            ).first()
            
            history.append({
                "id": dec.id,
                "recommendation": dec.decision,
                "policyResult": policy_eval.status if policy_eval else "N/A",
                "executionStatus": audit_log.status if audit_log else "Pending Execution",
                "timestamp": dec.created_at.isoformat(),
                "savings": dec.estimated_monthly_savings
            })
            
        return {
            "resource": resource,
            "history": history
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Database query failure: {str(e)}"
        )
