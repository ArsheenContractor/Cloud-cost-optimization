from abc import ABC, abstractmethod
from sqlalchemy.orm import Session
import json
from typing import Optional

from app.models import CloudResource, OptimizationCandidate, OptimizationDecision
from app.services.event_service import log_system_event
from app.services.pricing import (
    get_ec2_hourly_rate,
    get_ec2_monthly_cost,
    get_s3_monthly_cost,
    get_s3_glacier_monthly_cost,
    get_lambda_monthly_cost
)
from app.registry import ServiceRegistry
from app.assessment import ResourceAssessment
from app.config import settings


def generate_remediation_decisions(db: Session) -> dict:
    """
    Evaluates all monitored resources generically using registered strategies from ServiceRegistry.
    Saves generated decisions in optimization_decisions.
    """
    try:
        # 1. Query currently active decisions before soft-deactivation
        active_decisions = db.query(OptimizationDecision).filter(OptimizationDecision.is_active == True).all()
        active_ids = [d.id for d in active_decisions]

        # Preserve active SCHEDULED deadlines across pipeline cycles so the timer never restarts
        from datetime import datetime, timezone
        now_utc = datetime.now(timezone.utc)
        scheduled_deadlines = {}
        for d in active_decisions:
            if d.execution_stage == "SCHEDULED" and d.execution_due_at and d.execution_due_at > now_utc:
                scheduled_deadlines[(d.instance_id, d.decision)] = (d.execution_due_at, d.execution_stage)

        # 2. Soft-deactivate previous decisions
        db.query(OptimizationDecision).filter(OptimizationDecision.is_active == True).update(
            {OptimizationDecision.is_active: False}
        )
        db.flush()

        # 3. Transition corresponding non-terminal feedback records to Expired
        if active_ids:
            from app.models import RecommendationFeedback
            db.query(RecommendationFeedback).filter(
                RecommendationFeedback.decision_id.in_(active_ids),
                RecommendationFeedback.outcome.in_(["Generated", "Accepted"])
            ).update(
                {
                    RecommendationFeedback.outcome: "Expired",
                    RecommendationFeedback.reason_code: "RECOMMENDATION_EXPIRED",
                    RecommendationFeedback.reason_details: "Replaced by a newer decision evaluation run."
                },
                synchronize_session=False
            )
            db.flush()

        resources = db.query(CloudResource).all()
        decisions_created = 0
        breakdown = {
            "Recommend Stop": 0,
            "Recommend Resize": 0,
            "Recommend Manual Review": 0,
            "Recommend Keep Running": 0,
            "Recommend Delete Bucket": 0,
            "Recommend Glacier Transition": 0,
            "Recommend Delete Function": 0,
            "Recommend Memory Downscale": 0
        }

        for res in resources:
            from app.decision.scoring_engine import generate_and_score_all_actions
            new_decisions = generate_and_score_all_actions(db, res)
            if not new_decisions:
                continue

            db.flush()  # Populate new_decisions.id

            # Find the primary decision among generated decisions
            primary_decision = next((d for d in new_decisions if d.is_primary), None)
            if primary_decision:
                # Continuous Countdown: If this instance & action was already scheduled, preserve its target deadline
                sched_key = (res.resource_id, primary_decision.decision)
                if sched_key in scheduled_deadlines:
                    primary_decision.execution_due_at = scheduled_deadlines[sched_key][0]
                    primary_decision.execution_stage = scheduled_deadlines[sched_key][1]

                # Retrieve candidate and run assessment to pass to FeedbackLogger
                candidate = db.query(OptimizationCandidate).filter(
                    OptimizationCandidate.instance_id == res.resource_id,
                    OptimizationCandidate.is_active == True
                ).first()
                from app.assessment import AssessmentEngine
                assessment = AssessmentEngine.assess_resource(db, res, candidate)
                
                from app.ml.learning.feedback_logger import FeedbackLogger
                FeedbackLogger.log_initial_decision(
                    db=db,
                    decision_id=primary_decision.id,
                    resource=res,
                    assessment=assessment,
                    predicted_savings=primary_decision.estimated_monthly_savings
                )

                # Sprint 11: Map assessment engine output to decoupled AssessmentSnapshotDTO
                # and trigger snapshot compiler for this resource using DTO
                from app.schemas import AssessmentSnapshotDTO
                from app.services.explanation_snapshot_service import ExplanationSnapshotService
                
                dto = AssessmentSnapshotDTO(
                    features_snapshot=assessment.telemetry_summary or {},
                    shap_summary={
                        "base_value": getattr(assessment, "shap_base_value", 0.45),
                        "contributions": getattr(assessment, "shap_contributions", []),
                        "top_positive_contributors": getattr(assessment, "shap_top_positive", []),
                        "top_negative_contributors": getattr(assessment, "shap_top_negative", [])
                    },
                    model_version=assessment.model_provenance.get("utilization_profile", {}).get("model_version", "1.0.0") if (assessment.ml_applied and assessment.model_provenance) else "fallback-rules",
                    prediction_confidence=assessment.confidence,
                    prediction_metadata=assessment.model_provenance or {}
                )
                ExplanationSnapshotService.persist_snapshot(db, res, new_decisions, dto)

            decisions_created += len(new_decisions)
            
            for d_rec in new_decisions:
                label = d_rec.decision
                if label not in breakdown:
                    breakdown[label] = 0
                breakdown[label] += 1

        db.commit()

        log_system_event(
            db, 
            "DECISION", 
            "SUCCESS", 
            f"Decision Engine strategy matrix calculations completed: generated {decisions_created} recommendations."
        )

        return {
            "status": "success",
            "decisions_generated": decisions_created,
            "breakdown": breakdown
        }
    except Exception as e:
        db.rollback()
        log_system_event(
            db, 
            "DECISION", 
            "ERROR", 
            f"Decision Engine execution failed: {str(e)}"
        )
        return {
            "status": "error",
            "error": str(e)
        }



