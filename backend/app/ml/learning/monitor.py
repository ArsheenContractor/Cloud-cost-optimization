import logging
from sqlalchemy.orm import Session
from app.models import RecommendationFeedback

logger = logging.getLogger("app.ml.learning.monitor")

def get_performance_metrics(db: Session) -> dict:
    """
    Computes performance monitoring aggregates from recommendation feedback records.
    Relying exclusively on structured reason_code field for all analytics.
    """
    decision_count = db.query(RecommendationFeedback).count()

    if decision_count == 0:
        return {
            "decision_count": 0,
            "fallback_count": 0,
            "fallback_rate_percent": 0.0,
            "acceptance_rate_percent": 0.0,
            "rejection_rate_percent": 0.0,
            "execution_rate_percent": 0.0,
            "average_confidence_percent": 0.0,
            "total_predicted_savings": 0.0,
            "total_realized_savings": 0.0,
            "realized_savings_ratio": 0.0,
            "rejection_reasons_breakdown": {}
        }

    # Fallback Rate calculation
    fallback_count = db.query(RecommendationFeedback).filter(
        RecommendationFeedback.ml_applied == False
    ).count()
    fallback_rate = (fallback_count / decision_count) * 100.0

    # Acceptance, Rejection, Execution counts
    # Accepted recommendations are those currently in state Accepted, Executed, or Failed
    accepted_count = db.query(RecommendationFeedback).filter(
        RecommendationFeedback.outcome.in_(["Accepted", "Executed", "Failed"])
    ).count()
    rejection_count = db.query(RecommendationFeedback).filter(
        RecommendationFeedback.outcome == "Rejected"
    ).count()
    execution_count = db.query(RecommendationFeedback).filter(
        RecommendationFeedback.outcome == "Executed"
    ).count()

    acceptance_rate = (accepted_count / decision_count) * 100.0
    rejection_rate = (rejection_count / decision_count) * 100.0
    execution_rate = (execution_count / decision_count) * 100.0

    # Average Classifier Confidence across all ML-applied records
    ml_records = db.query(RecommendationFeedback).filter(
        RecommendationFeedback.ml_applied == True
    ).all()
    confidences = [
        r.predictions.get("confidence", 0.0) for r in ml_records
        if r.predictions and r.predictions.get("confidence") is not None
    ]
    avg_confidence = (sum(confidences) / len(confidences)) * 100.0 if confidences else 0.0

    # Savings metrics
    total_predicted = sum(r.predicted_savings for r in db.query(RecommendationFeedback).all())
    total_realized = sum(r.realized_savings for r in db.query(RecommendationFeedback).all())
    realized_ratio = (total_realized / total_predicted) if total_predicted > 0 else 0.0

    # Rejection Reasons Breakdown based strictly on reason_code (reason_details is omitted)
    rejections = db.query(RecommendationFeedback).filter(
        RecommendationFeedback.outcome == "Rejected"
    ).all()
    
    rejection_breakdown = {}
    for r in rejections:
        code = r.reason_code or "UNSPECIFIED"
        rejection_breakdown[code] = rejection_breakdown.get(code, 0) + 1

    return {
        "decision_count": decision_count,
        "fallback_count": fallback_count,
        "fallback_rate_percent": round(fallback_rate, 2),
        "acceptance_rate_percent": round(acceptance_rate, 2),
        "rejection_rate_percent": round(rejection_rate, 2),
        "execution_rate_percent": round(execution_rate, 2),
        "average_confidence_percent": round(avg_confidence, 2),
        "total_predicted_savings": round(total_predicted, 2),
        "total_realized_savings": round(total_realized, 2),
        "realized_savings_ratio": round(realized_ratio, 4),
        "rejection_reasons_breakdown": rejection_breakdown
    }
