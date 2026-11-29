import os
import json
import logging
from sqlalchemy.orm import Session
from app.models import RecommendationFeedback

logger = logging.getLogger("app.ml.learning.lineage_tracker")

def get_lineage_report(db: Session, models_dir: str = "./models") -> dict:
    """
    Scans model directory and feedback database logs to construct a lineage map:
    Training Dataset Version -> Model Version (with training timestamp) -> Feedback Dataset Version.
    """
    lineage_records = []
    
    # 1. Fetch unique combinations of (resource_type, model_version, dataset_version) from DB feedback records
    db_configs = db.query(
        RecommendationFeedback.resource_type,
        RecommendationFeedback.model_version,
        RecommendationFeedback.dataset_version
    ).distinct().all()

    seen_pairs = set()

    for row in db_configs:
        service_type = row[0].lower()
        model_version = row[1]
        training_dataset_version = row[2]
        
        seen_pairs.add((service_type, model_version))

        # Attempt to read model metadata to fetch train timestamp
        train_timestamp = None
        try:
            meta_filename = f"model_{service_type}_utilization_profile_{model_version}_metadata.json"
            meta_path = os.path.join(models_dir, meta_filename)
            if os.path.exists(meta_path):
                with open(meta_path, "r") as f:
                    meta = json.load(f)
                    train_timestamp = meta.get("train_timestamp")
        except Exception as e:
            logger.warning(f"Failed to read metadata for lineage calculation: {str(e)}")

        lineage_records.append({
            "service_type": service_type,
            "model_version": model_version,
            "train_timestamp": train_timestamp,
            "training_dataset_version": training_dataset_version,
            "feedback_dataset_version": f"feedback-{training_dataset_version}"
        })

    # 2. Fallback scan: read models directory for any registered model metadata that might not have feedback entries yet
    if os.path.exists(models_dir):
        for file in os.listdir(models_dir):
            if file.startswith("model_") and file.endswith("_metadata.json"):
                # File format: model_{service}_{target}_{version}_metadata.json
                # We target utilization_profile target for lineage mapping representation
                parts = file.split("_")
                if len(parts) >= 6 and parts[2] == "utilization" and parts[3] == "profile":
                    service_type = parts[1].lower()
                    model_version = parts[4]

                    if (service_type, model_version) not in seen_pairs:
                        try:
                            meta_path = os.path.join(models_dir, file)
                            with open(meta_path, "r") as f:
                                meta = json.load(f)
                                train_timestamp = meta.get("train_timestamp")
                                # Read training dataset version
                                training_dataset_version = meta.get("dataset_version") or meta.get("hyperparameters", {}).get("dataset_version") or "1.0.0"

                            lineage_records.append({
                                "service_type": service_type,
                                "model_version": model_version,
                                "train_timestamp": train_timestamp,
                                "training_dataset_version": training_dataset_version,
                                "feedback_dataset_version": f"feedback-{training_dataset_version}"
                            })
                            seen_pairs.add((service_type, model_version))
                        except Exception as e:
                            logger.warning(f"Error parsing metadata file {file} for lineage: {str(e)}")

    # Sort report by service type and model version
    lineage_records.sort(key=lambda x: (x["service_type"], x["model_version"]))

    return {
        "lineage_records": lineage_records
    }
