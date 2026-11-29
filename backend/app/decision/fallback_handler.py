from sqlalchemy.orm import Session
from app.models import OptimizationDecision, RecommendationFeedback, SystemEvent
from app.services.event_service import log_system_event

def handle_decision_rejection(db: Session, rejected_decision_id: int):
    """
    Deactivates the rejected decision and promotes the next-highest ranked compliant alternative.
    Recursively validates promoted options.
    """
    # 1. Retrieve the rejected decision
    rejected = db.query(OptimizationDecision).filter(OptimizationDecision.id == rejected_decision_id).first()
    if not rejected:
        return

    # Deactivate the rejected decision
    rejected.is_active = False
    rejected.is_primary = False
    db.commit()

    instance_id = rejected.instance_id

    # Find all feedback records that are in "Rejected" state for this resource to avoid loops
    rejected_decision_ids = db.query(RecommendationFeedback.decision_id).filter(
        RecommendationFeedback.resource_id == instance_id,
        RecommendationFeedback.outcome == "Rejected"
    ).all()
    rejected_ids = [r[0] for r in rejected_decision_ids]

    # 2. Find the next compliant alternative
    # Filter: is_active = False, is_policy_compliant = True, ID not in rejected_ids
    # Order by: rank_order ASC
    next_alt = db.query(OptimizationDecision).filter(
        OptimizationDecision.instance_id == instance_id,
        OptimizationDecision.is_active == False,
        OptimizationDecision.is_policy_compliant == True,
        ~OptimizationDecision.id.in_(rejected_ids)
    ).order_by(OptimizationDecision.rank_order.asc()).first()

    if next_alt:
        # Promote the alternative (keep rank_order immutable)
        next_alt.is_active = True
        next_alt.is_primary = True
        db.commit()

        # Ensure a RecommendationFeedback record exists for the promoted alternative
        rejected_feedback = db.query(RecommendationFeedback).filter(
            RecommendationFeedback.decision_id == rejected_decision_id
        ).first()

        if rejected_feedback:
            # Check if feedback for promoted alt already exists
            existing_feedback = db.query(RecommendationFeedback).filter(
                RecommendationFeedback.decision_id == next_alt.id
            ).first()
            if not existing_feedback:
                new_feedback = RecommendationFeedback(
                    decision_id=next_alt.id,
                    resource_id=next_alt.instance_id,
                    resource_type=rejected_feedback.resource_type,
                    model_version=rejected_feedback.model_version,
                    dataset_version=rejected_feedback.dataset_version,
                    prediction_timestamp=rejected_feedback.prediction_timestamp,
                    ml_applied=rejected_feedback.ml_applied,
                    fallback_reason=rejected_feedback.fallback_reason,
                    features=rejected_feedback.features,
                    predictions=rejected_feedback.predictions,
                    outcome="Generated",
                    reason_code=None,
                    reason_details=None,
                    predicted_savings=next_alt.estimated_monthly_savings,
                    realized_savings=0.0,
                    attribution_method=None
                )
                db.add(new_feedback)
                db.commit()

        log_system_event(
            db,
            "DECISION",
            "INFO",
            f"Fallback promotion: Promoted alternative decision '{next_alt.decision}' (Rank: {next_alt.rank_order}) for resource {instance_id}."
        )

        # Trigger full Policy Engine validation on the newly promoted active recommendation
        from app.policy.policy_engine import validate_decisions_against_policies
        validate_decisions_against_policies(db)
    else:
        # Exhausted all compliant alternatives
        log_system_event(
            db,
            "DECISION",
            "WARNING",
            f"Fallback promotion exhausted: No compliant alternative recommendations remain for resource {instance_id}. Optimization status is transitioned to Pending Manual Review."
        )
