import os
import json
import logging
from datetime import datetime, timezone, timedelta
from sqlalchemy.orm import Session
from app.models import RecommendationFeedback, OptimizationDecision
from app.config import settings

logger = logging.getLogger("app.ml.learning.feedback_logger")

def get_dataset_version_from_metadata(service_type: str, model_version: str, models_dir: str = "./models") -> str:
    """
    Attempts to read dataset_version from model companion metadata.
    Defaults to '1.0.0' if file is missing or key is absent.
    """
    try:
        meta_filename = f"model_{service_type.lower()}_utilization_profile_{model_version}_metadata.json"
        meta_path = os.path.join(models_dir, meta_filename)
        if os.path.exists(meta_path):
            with open(meta_path, "r") as f:
                meta = json.load(f)
                # Check within metadata top-level or hyperparameters
                val = meta.get("dataset_version") or meta.get("hyperparameters", {}).get("dataset_version")
                if val:
                    return str(val)
    except Exception as e:
        logger.warning(f"Error reading dataset version from metadata: {str(e)}")
    return "1.0.0"

class FeedbackLogger:
    @staticmethod
    def log_initial_decision(
        db: Session,
        decision_id: int,
        resource,
        assessment,
        predicted_savings: float,
        models_dir: str = "./models"
    ) -> RecommendationFeedback:
        """
        Creates and stores the initial feedback record for a newly generated recommendation.
        Logs the finalized feature vector, predictions, model version, and dataset version.
        """
        # Resolve model and dataset versions
        model_version = "1.0.0"
        if assessment.model_provenance and "utilization_profile" in assessment.model_provenance:
            model_version = assessment.model_provenance["utilization_profile"].get("model_version", "1.0.0")

        dataset_version = get_dataset_version_from_metadata(resource.resource_type, model_version, models_dir)

        # Clear existing feedback for this decision if any
        existing = db.query(RecommendationFeedback).filter(RecommendationFeedback.decision_id == decision_id).first()
        if existing:
            db.delete(existing)
            db.flush()

        # Build feature vector dictionary (features passed to the model)
        # Note: assessment.telemetry_summary holds the exact feature dict extracted during inference
        features_dict = assessment.telemetry_summary or {}

        # Build prediction targets dictionary
        predictions_dict = {
            "utilization_profile": assessment.utilization_profile,
            "performance_risk_score": assessment.performance_risk_score,
            "optimization_potential_score": assessment.optimization_potential_score,
            "confidence": assessment.confidence,
            "probabilities": assessment.probabilities or {}
        }

        feedback = RecommendationFeedback(
            decision_id=decision_id,
            resource_id=resource.resource_id,
            resource_type=resource.resource_type.lower(),
            model_version=model_version,
            dataset_version=dataset_version,
            prediction_timestamp=datetime.now(timezone.utc),
            ml_applied=assessment.ml_applied,
            fallback_reason=assessment.fallback_reason,
            features=features_dict,
            predictions=predictions_dict,
            outcome="Generated",
            reason_code=None,
            reason_details=None,
            predicted_savings=predicted_savings,
            realized_savings=0.0,
            attribution_method=None
        )

        db.add(feedback)
        db.flush()
        db.refresh(feedback)
        logger.info(f"Logged initial recommendation feedback for decision {decision_id} (Resource: {resource.resource_id})")
        return feedback

    @staticmethod
    def transition_outcome(
        db: Session,
        decision_id: int,
        outcome: str,
        reason_code: str = None,
        reason_details: str = None
    ) -> RecommendationFeedback:
        """
        Transitions the lifecycle state of a recommendation and saves structured outcome details.
        """
        feedback = db.query(RecommendationFeedback).filter(RecommendationFeedback.decision_id == decision_id).first()
        if not feedback:
            logger.warning(f"No recommendation feedback record found for decision ID {decision_id}")
            return None

        # Validate basic state transitions
        valid_transitions = {
            "Generated": ["Accepted", "Rejected", "Expired"],
            "Accepted": ["Executed", "Failed", "Rejected", "Expired"],
            "Rejected": ["Accepted"],
            "Executed": [],
            "Failed": ["Executed"],
            "Expired": []
        }

        current_outcome = feedback.outcome
        # If terminal state already reached, print a log but allow updates if forcing (e.g. execution update)
        if current_outcome in ["Executed", "Expired"] and outcome != current_outcome:
            logger.warning(f"Attempting to transition from terminal state '{current_outcome}' to '{outcome}' for decision {decision_id}")

        feedback.outcome = outcome
        if reason_code:
            feedback.reason_code = reason_code
        if reason_details is not None:
            feedback.reason_details = reason_details

        db.commit()
        db.refresh(feedback)
        logger.info(f"Transitioned decision {decision_id} outcome from '{current_outcome}' to '{outcome}' (Code: {reason_code})")
        
        if outcome == "Rejected":
            try:
                from app.decision.fallback_handler import handle_decision_rejection
                handle_decision_rejection(db, decision_id)
            except Exception as e:
                logger.error(f"Failed to trigger fallback handler for decision {decision_id}: {str(e)}")
                
        return feedback

    @staticmethod
    def sweep_expired_recommendations(db: Session, threshold_days: int = 30) -> int:
        """
        Sweeps the database for pending recommendations older than threshold_days and marks them as Expired.
        """
        cutoff_time = datetime.now(timezone.utc) - timedelta(days=threshold_days)
        
        expired_records = db.query(RecommendationFeedback).filter(
            RecommendationFeedback.outcome.in_(["Generated", "Accepted"]),
            RecommendationFeedback.created_at <= cutoff_time
        ).all()

        count = 0
        for rec in expired_records:
            rec.outcome = "Expired"
            rec.reason_code = "RECOMMENDATION_EXPIRED"
            rec.reason_details = f"Automatically expired after exceeding the {threshold_days}-day limit."
            count += 1

        if count > 0:
            db.commit()
            logger.info(f"Expired {count} pending recommendations older than {threshold_days} days.")
        
        return count
