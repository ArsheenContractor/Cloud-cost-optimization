import os
import logging
import pandas as pd
from sqlalchemy.orm import Session
from app.models import RecommendationFeedback

logger = logging.getLogger("app.ml.learning.retraining_prep")

def prepare_retraining_data(db: Session, service_type: str) -> dict:
    """
    Gathers all feedback records in terminal states (Executed, Rejected, Expired)
    for a given service type, flattens their features and predictions,
    and exports them to backend/datasets/retraining/ for future developer review/relabeling.
    Note: reason_details is audit-only and completely omitted from the export.
    """
    service = service_type.lower()
    
    # Query terminal records
    records = db.query(RecommendationFeedback).filter(
        RecommendationFeedback.resource_type == service,
        RecommendationFeedback.outcome.in_(["Executed", "Rejected", "Expired"])
    ).all()

    if not records:
        logger.info(f"No terminal feedback records found for retraining preparation of {service}")
        return {
            "status": "no_data",
            "message": f"No terminal feedback records found for service type: {service}",
            "file_path": None,
            "record_count": 0
        }

    flat_rows = []
    for rec in records:
        # Initial row dict with metadata (excluding reason_details)
        row = {
            "decision_id": rec.decision_id,
            "resource_id": rec.resource_id,
            "resource_type": rec.resource_type,
            "model_version": rec.model_version,
            "dataset_version": rec.dataset_version,
            "prediction_timestamp": rec.prediction_timestamp.isoformat() if rec.prediction_timestamp else None,
            "ml_applied": rec.ml_applied,
            "fallback_reason": rec.fallback_reason,
            "outcome": rec.outcome,
            "reason_code": rec.reason_code,
            "predicted_savings": rec.predicted_savings,
            "realized_savings": rec.realized_savings,
            "attribution_method": rec.attribution_method,
            "feedback_record_created_at": rec.created_at.isoformat() if rec.created_at else None
        }

        # 1. Flatten predictions dict
        preds = rec.predictions or {}
        row["pred_utilization_profile"] = preds.get("utilization_profile")
        row["pred_performance_risk_score"] = preds.get("performance_risk_score")
        row["pred_optimization_potential_score"] = preds.get("optimization_potential_score")
        row["pred_confidence"] = preds.get("confidence")
        
        # 2. Flatten inference features dict
        features = rec.features or {}
        for k, v in features.items():
            row[f"feature_{k}"] = v

        flat_rows.append(row)

    # Convert to DataFrame
    df = pd.DataFrame(flat_rows)

    # Establish target output directory: backend/datasets/retraining/
    datasets_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "datasets", "retraining"))
    os.makedirs(datasets_dir, exist_ok=True)
    
    file_path = os.path.join(datasets_dir, f"retrain_{service}_feedback.csv")
    df.to_csv(file_path, index=False)
    
    logger.info(f"Exported {len(records)} terminal feedback records to {file_path}")

    return {
        "status": "success",
        "record_count": len(records),
        "file_path": os.path.abspath(file_path)
    }
