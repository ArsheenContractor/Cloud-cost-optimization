from fastapi import APIRouter, Depends, Query, HTTPException, status
from sqlalchemy.orm import Session
from typing import List, Optional

from app.database import get_db
from app.models import OptimizationCandidate
from app.schemas import OptimizationCandidateResponse
from app.rules.rule_evaluator import evaluate_business_rules

router = APIRouter(prefix="/recommendations", tags=["Rule Engine"])

@router.get("", response_model=None)
def get_recommendations(
    rule_name: Optional[str] = None,
    severity: Optional[str] = None,
    is_active: bool = Query(default=True),
    include_config: bool = Query(False, description="Include rules configuration and statistics"),
    db: Session = Depends(get_db)
):
    """
    Retrieves active or historical optimization candidates identified by the rule engine.
    Can be filtered by rule_name and severity level.
    """
    try:
        query = db.query(OptimizationCandidate).filter(~OptimizationCandidate.instance_id.like("synth-%"))
        if is_active:
            query = query.filter(OptimizationCandidate.is_active == True)
        if rule_name:
            query = query.filter(OptimizationCandidate.rule_name == rule_name)
        if severity:
            query = query.filter(OptimizationCandidate.severity == severity)
            
        results = query.order_by(OptimizationCandidate.created_at.desc()).all()
        
        if not include_config:
            return results

        from app.models import CloudResource
        
        ec2_count = db.query(CloudResource).filter(CloudResource.resource_type == "ec2", CloudResource.state != "deleted", ~CloudResource.resource_id.like("synth-%")).count()
        s3_count = db.query(CloudResource).filter(CloudResource.resource_type == "s3", CloudResource.state != "deleted", ~CloudResource.resource_id.like("synth-%")).count()
        lambda_count = db.query(CloudResource).filter(CloudResource.resource_type == "lambda", CloudResource.state != "deleted", ~CloudResource.resource_id.like("synth-%")).count()

        ec2_triggered = 0
        s3_triggered = 0
        lambda_triggered = 0

        resources = db.query(CloudResource).filter(~CloudResource.resource_id.like("synth-%")).all()
        res_types = {r.resource_id: r.resource_type for r in resources}

        for cand in results:
            t = res_types.get(cand.instance_id, "ec2")
            if t == "ec2":
                ec2_triggered += 1
            elif t == "s3":
                s3_triggered += 1
            elif t == "lambda":
                lambda_triggered += 1

        stats = {
            "ec2": {"defined": 3, "evaluated": ec2_count * 3, "triggered": ec2_triggered},
            "s3": {"defined": 3, "evaluated": s3_count * 3, "triggered": s3_triggered},
            "lambda": {"defined": 3, "evaluated": lambda_count * 3, "triggered": lambda_triggered}
        }

        rules_config = {
            "ec2": [
                {"id": 1, "name": "Idle Resource Rule (Critical)", "severity": "Critical", "threshold": "Avg CPU < 5% & Net < 1MB"},
                {"id": 2, "name": "Underutilized Resource Rule (Warning)", "severity": "Warning", "threshold": "Avg CPU < 15% & Net < 50MB"},
                {"id": 3, "name": "Oversized Resource Rule (Info)", "severity": "Info", "threshold": "Avg CPU < 20% & Peak CPU < 40%"}
            ],
            "s3": [
                {"id": 1, "name": "Empty Bucket Rule (Critical)", "severity": "Critical", "threshold": "Size < 100KB & Objects = 0"},
                {"id": 2, "name": "Inactive Bucket Rule (Warning)", "severity": "Warning", "threshold": "Low API request activity"},
                {"id": 3, "name": "Storage Class Optimization (Info)", "severity": "Info", "threshold": "Size > 10GB & Infrequent Access"}
            ],
            "lambda": [
                {"id": 1, "name": "Unused Function Rule (Critical)", "severity": "Critical", "threshold": "0 Invocations in last 24h"},
                {"id": 2, "name": "Memory Optimization Rule (Warning)", "severity": "Warning", "threshold": "Peak memory utilization < 20%"},
                {"id": 3, "name": "Error/Timeout Review (Info)", "severity": "Info", "threshold": "Error rate > 5% or long duration"}
            ]
        }

        return {
            "candidates": results,
            "stats": stats,
            "rules_config": rules_config
        }
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Database query failure: {str(e)}"
        )

@router.post("/evaluate", status_code=status.HTTP_200_OK)
def trigger_rule_evaluation(db: Session = Depends(get_db)):
    """
    Triggers rule engine analysis dynamically across all instances based on telemetry.
    Saves and updates findings in optimization_candidates.
    """
    result = evaluate_business_rules(db)
    if result.get("status") == "error":
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=result.get("error", "Rule evaluation execution failed")
        )
    return result
