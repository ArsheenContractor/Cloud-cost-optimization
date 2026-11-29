import os
import logging
import numpy as np
import pandas as pd
from sqlalchemy.orm import Session
from app.models import RecommendationFeedback

logger = logging.getLogger("app.ml.learning.drift_detector")

def calculate_psi(expected_values, actual_values, num_bins: int = 10) -> float:
    """
    Computes the Population Stability Index (PSI) between expected (baseline)
    and actual (inference) distributions.
    """
    expected = np.array(expected_values, dtype=np.float64)
    actual = np.array(actual_values, dtype=np.float64)

    if len(expected) == 0 or len(actual) == 0:
        return 0.0

    # Calculate bin edges based on expected (baseline) quantiles
    percentiles = np.linspace(0, 100, num_bins + 1)
    bin_edges = np.percentile(expected, percentiles)
    bin_edges = np.unique(bin_edges)

    # If all values are identical, create a single bin around that value
    if len(bin_edges) < 2:
        bin_edges = np.array([bin_edges[0] - 1e-5, bin_edges[0] + 1e-5])

    # Standardize boundary edges to avoid boundary mismatch
    bin_edges[0] -= 1e-5
    bin_edges[-1] += 1e-5

    # Compute frequencies
    expected_counts, _ = np.histogram(expected, bins=bin_edges)
    actual_counts, _ = np.histogram(actual, bins=bin_edges)

    # Convert to fractions
    expected_pcts = expected_counts / len(expected)
    actual_pcts = actual_counts / len(actual)

    # Adjust for zeros to avoid log(0) and division by zero
    expected_pcts = np.where(expected_pcts == 0.0, 1e-4, expected_pcts)
    actual_pcts = np.where(actual_pcts == 0.0, 1e-4, actual_pcts)

    # Compute PSI
    psi = np.sum((actual_pcts - expected_pcts) * np.log(actual_pcts / expected_pcts))
    return float(psi)

def calculate_categorical_psi(expected_categories, actual_categories) -> float:
    """
    Computes PSI for categorical values by mapping categories to discrete frequencies.
    """
    expected_series = pd.Series(expected_categories).dropna().astype(str)
    actual_series = pd.Series(actual_categories).dropna().astype(str)

    if expected_series.empty or actual_series.empty:
        return 0.0

    # Align unique values across both datasets
    all_categories = sorted(list(set(expected_series.unique()).union(actual_series.unique())))

    expected_counts = expected_series.value_counts().reindex(all_categories, fill_value=0)
    actual_counts = actual_series.value_counts().reindex(all_categories, fill_value=0)

    # Convert to percentages
    expected_pcts = expected_counts.values / len(expected_series)
    actual_pcts = actual_counts.values / len(actual_series)

    # Adjust for zeros
    expected_pcts = np.where(expected_pcts == 0.0, 1e-4, expected_pcts)
    actual_pcts = np.where(actual_pcts == 0.0, 1e-4, actual_pcts)

    # Compute PSI
    psi = np.sum((actual_pcts - expected_pcts) * np.log(actual_pcts / expected_pcts))
    return float(psi)

def interpret_psi(psi_score: float) -> tuple:
    """
    Interprets PSI values.
    Returns: (status_string, warning_flag)
    """
    if psi_score < 0.1:
        return "Stable", False
    elif psi_score < 0.25:
        return "Moderate Drift", True
    else:
        return "Significant Drift", True

def detect_drift(db: Session, service_type: str, min_samples: int = 100) -> dict:
    """
    Main orchestrator for feature and prediction drift calculations.
    """
    service = service_type.lower()
    
    # Check sample size count in recommendation_feedback
    sample_count = db.query(RecommendationFeedback).filter(
        RecommendationFeedback.resource_type == service
    ).count()

    if sample_count < min_samples:
        return {
            "service_type": service,
            "status": "Insufficient Samples",
            "sample_count": sample_count,
            "min_samples_required": min_samples,
            "feature_drift": [],
            "prediction_drift": []
        }

    # Locate dataset splits
    datasets_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "datasets"))
    feat_train_file = os.path.join(datasets_dir, f"dataset_{service}_train.csv")
    lbl_train_file = os.path.join(datasets_dir, f"labels_{service}_train.csv")

    if not os.path.exists(feat_train_file) or not os.path.exists(lbl_train_file):
        raise FileNotFoundError(f"Baseline training datasets missing in: {datasets_dir}")

    # Load baseline training splits
    df_feat_train = pd.read_csv(feat_train_file)
    df_lbl_train = pd.read_csv(lbl_train_file)

    # Query all feedback records for target service
    records = db.query(RecommendationFeedback).filter(
        RecommendationFeedback.resource_type == service
    ).all()

    # 1. Feature Drift Calculation
    feature_drift_results = []
    # Identify continuous numeric features from training dataset
    numeric_features = [
        col for col in df_feat_train.columns
        if col not in ["resource_id", "window_start_time", "window_end_time", "memory_missing_reason", "storage_missing_reason"]
        and pd.api.types.is_numeric_dtype(df_feat_train[col])
    ]

    for feat in numeric_features:
        # Extract baseline
        expected_values = df_feat_train[feat].dropna().values
        
        # Extract actual inference
        actual_values = [
            r.features.get(feat) for r in records
            if r.features and r.features.get(feat) is not None
        ]
        
        if len(expected_values) > 0 and len(actual_values) > 0:
            psi_score = calculate_psi(expected_values, actual_values)
            status, warning = interpret_psi(psi_score)
            feature_drift_results.append({
                "feature_name": feat,
                "psi_score": round(psi_score, 4),
                "drift_status": status,
                "warning_flag": warning
            })
            if warning:
                logger.warning(f"Drift alert: Feature '{feat}' in service '{service}' shows {status} (PSI: {psi_score:.4f})")

    # 2. Prediction Drift Calculation
    prediction_drift_results = []

    # Map target columns in labels_train: utilization_profile, optimization_potential, performance_risk
    # target 1: utilization_profile (categorical)
    if "utilization_profile" in df_lbl_train.columns:
        expected_profiles = df_lbl_train["utilization_profile"].values
        actual_profiles = [
            r.predictions.get("utilization_profile") for r in records
            if r.predictions and r.predictions.get("utilization_profile") is not None
        ]
        if len(expected_profiles) > 0 and len(actual_profiles) > 0:
            psi_score = calculate_categorical_psi(expected_profiles, actual_profiles)
            status, warning = interpret_psi(psi_score)
            prediction_drift_results.append({
                "target_name": "utilization_profile",
                "psi_score": round(psi_score, 4),
                "drift_status": status,
                "warning_flag": warning
            })

    # targets 2 & 3: optimization_potential & performance_risk (continuous)
    continuous_targets = {
        "optimization_potential": "optimization_potential_score",
        "performance_risk": "performance_risk_score"
    }

    for label_col, prediction_key in continuous_targets.items():
        if label_col in df_lbl_train.columns:
            expected_values = df_lbl_train[label_col].dropna().values
            actual_values = [
                r.predictions.get(prediction_key) for r in records
                if r.predictions and r.predictions.get(prediction_key) is not None
            ]
            if len(expected_values) > 0 and len(actual_values) > 0:
                psi_score = calculate_psi(expected_values, actual_values)
                status, warning = interpret_psi(psi_score)
                prediction_drift_results.append({
                    "target_name": label_col,
                    "psi_score": round(psi_score, 4),
                    "drift_status": status,
                    "warning_flag": warning
                })

    return {
        "service_type": service,
        "status": "Success",
        "sample_count": sample_count,
        "min_samples_required": min_samples,
        "feature_drift": feature_drift_results,
        "prediction_drift": prediction_drift_results
    }
