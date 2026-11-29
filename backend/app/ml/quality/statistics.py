import numpy as np
import pandas as pd
from typing import List, Dict, Any

def calculate_numeric_stats(series: pd.Series) -> Dict[str, Any]:
    """Calculates statistical metrics for a numeric series."""
    clean_series = series.dropna()
    if clean_series.empty:
        return {
            "count": 0, "mean": 0.0, "median": 0.0, "std": 0.0,
            "min": 0.0, "max": 0.0, "var": 0.0,
            "p10": 0.0, "p25": 0.0, "p50": 0.0, "p75": 0.0, "p90": 0.0, "p95": 0.0
        }
        
    desc = clean_series.describe(percentiles=[.10, .25, .50, .75, .90, .95]).to_dict()
    return {
        "count": int(desc["count"]),
        "mean": float(desc["mean"]),
        "median": float(desc["50%"]),
        "std": float(desc["std"]) if not pd.isna(desc["std"]) else 0.0,
        "min": float(desc["min"]),
        "max": float(desc["max"]),
        "var": float(clean_series.var()) if len(clean_series) > 1 else 0.0,
        "p10": float(desc["10%"]),
        "p25": float(desc["25%"]),
        "p50": float(desc["50%"]),
        "p75": float(desc["75%"]),
        "p90": float(desc["90%"]),
        "p95": float(desc["95%"])
    }

def calculate_distribution_metrics(series: pd.Series) -> Dict[str, Any]:
    """Calculates distribution profiles including skewness, constant check, and outlier counts."""
    clean_series = series.dropna()
    if clean_series.empty:
        return {
            "skewness": 0.0, "kurtosis": 0.0, "is_constant": False, 
            "is_low_variance": False, "outlier_count": 0, "outlier_percentage": 0.0
        }

    # Skewness and Kurtosis
    skew = float(clean_series.skew()) if not pd.isna(clean_series.skew()) else 0.0
    kurt = float(clean_series.kurtosis()) if not pd.isna(clean_series.kurtosis()) else 0.0
    
    # Constant and Low Variance checks
    var = float(clean_series.var()) if len(clean_series) > 1 else 0.0
    is_constant = var == 0.0
    is_low_variance = var < 1e-4

    # Outlier Detection via IQR Method
    q25 = clean_series.quantile(0.25)
    q75 = clean_series.quantile(0.75)
    iqr = q75 - q25
    
    outlier_count = 0
    if iqr > 0:
        lower_bound = q25 - 1.5 * iqr
        upper_bound = q75 + 1.5 * iqr
        outliers = clean_series[(clean_series < lower_bound) | (clean_series > upper_bound)]
        outlier_count = len(outliers)

    outlier_pct = (outlier_count / len(clean_series) * 100.0) if len(clean_series) > 0 else 0.0

    return {
        "skewness": round(skew, 4),
        "kurtosis": round(kurt, 4),
        "is_constant": is_constant,
        "is_low_variance": is_low_variance,
        "outlier_count": outlier_count,
        "outlier_percentage": round(outlier_pct, 2)
    }

def calculate_feature_correlations(df: pd.DataFrame, threshold: float, method: str = "pearson") -> List[Dict[str, Any]]:
    """Computes correlation matrices and finds highly correlated pairs above threshold."""
    numeric_df = df.select_dtypes(include=[np.number])
    if numeric_df.empty or len(numeric_df.columns) < 2:
        return []

    # Drop columns with zero variance to prevent correlation NaNs
    valid_cols = [col for col in numeric_df.columns if numeric_df[col].var() > 0]
    if len(valid_cols) < 2:
        return []
    
    corr_matrix = numeric_df[valid_cols].corr(method=method)
    
    high_corr_pairs = []
    columns = corr_matrix.columns
    for i in range(len(columns)):
        for j in range(i + 1, len(columns)):
            col1 = columns[i]
            col2 = columns[j]
            val = corr_matrix.iloc[i, j]
            if abs(val) >= threshold:
                high_corr_pairs.append({
                    "feature1": col1,
                    "feature2": col2,
                    "correlation": round(float(val), 4)
                })
                
    # Sort by absolute correlation descending
    high_corr_pairs.sort(key=lambda x: abs(x["correlation"]), reverse=True)
    return high_corr_pairs

def calculate_drift_metrics(df_train: pd.DataFrame, df_test: pd.DataFrame, threshold: float) -> List[Dict[str, Any]]:
    """
    Performs a lightweight heuristic drift warning by comparing means/std devs
    of numeric features between Train and Test splits.
    """
    numeric_cols = df_train.select_dtypes(include=[np.number]).columns
    drift_warnings = []

    for col in numeric_cols:
        if col not in df_test.columns:
            continue

        train_clean = df_train[col].dropna()
        test_clean = df_test[col].dropna()

        if train_clean.empty or test_clean.empty:
            continue

        t_mean = float(train_clean.mean())
        t_std = float(train_clean.std())
        te_mean = float(test_clean.mean())

        # If train_std is 0, relative drift check is 0 unless test mean is different
        if t_std > 0:
            drift = abs(t_mean - te_mean) / t_std
        else:
            drift = abs(t_mean - te_mean) if t_mean != te_mean else 0.0

        if drift >= threshold:
            drift_warnings.append({
                "feature": col,
                "train_mean": round(t_mean, 4),
                "test_mean": round(te_mean, 4),
                "relative_drift": round(drift, 4)
            })

    return drift_warnings
