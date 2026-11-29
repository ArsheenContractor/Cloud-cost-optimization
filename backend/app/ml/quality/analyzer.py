import os
import json
import pandas as pd
from typing import List, Dict, Any, Tuple
from app.ml.quality.statistics import (
    calculate_numeric_stats, 
    calculate_distribution_metrics, 
    calculate_feature_correlations
)

class DatasetAnalyzer:
    def __init__(self, service_type: str, features_list: List[str], label_columns: List[str]):
        """
        Initializes the dataset analyzer with service details.
        """
        self.service_type = service_type
        self.features_list = features_list
        self.label_columns = label_columns

    def load_and_join_datasets(self, features_path: str, labels_path: str) -> Tuple[pd.DataFrame, Dict[str, Any]]:
        """
        Loads features and standalone labels, verifies version alignment,
        subtracts excluded metadata counts, and performs a 1-to-1 join.
        """
        # Load features and labels
        if features_path.endswith(".csv"):
            df_features = pd.read_csv(features_path)
        else:
            df_features = pd.read_parquet(features_path)

        if labels_path.endswith(".csv"):
            df_labels = pd.read_csv(labels_path)
        else:
            df_labels = pd.read_parquet(labels_path)

        # Retrieve companion label metadata to check exclusions
        label_meta_path = labels_path.replace(".csv", "_metadata.json").replace(".parquet", "_metadata.json")
        excluded_count = 0
        exclusion_reasons = {}
        
        if os.path.exists(label_meta_path):
            with open(label_meta_path, "r") as f:
                meta = json.load(f)
            ex_metrics = meta.get("exclusion_metrics", {})
            excluded_count = ex_metrics.get("samples_excluded_insufficient_telemetry", 0)
            exclusion_reasons = ex_metrics.get("exclusion_reasons", {})

        # Structural validation: check expected counts
        expected_labeled_count = len(df_features) - excluded_count
        if expected_labeled_count != len(df_labels):
            raise ValueError(
                f"Structural integrity mismatch! Features row count ({len(df_features)}) minus "
                f"excluded samples ({excluded_count}) is {expected_labeled_count}, "
                f"but labels file contains {len(df_labels)} rows."
            )

        # Merge on deterministic join keys
        merged_df = pd.merge(
            df_features,
            df_labels,
            on=["resource_id", "window_end_time"],
            suffixes=("_feat", "_label")
        )

        if len(merged_df) != len(df_labels):
            raise ValueError(
                f"Join integrity violation! Merged rows count is {len(merged_df)}, "
                f"but labels file contains {len(df_labels)} rows. Some labels could not be joined."
            )

        structural_audit = {
            "features_total_rows": len(df_features),
            "labels_total_rows": len(df_labels),
            "excluded_samples_count": excluded_count,
            "exclusion_reasons": exclusion_reasons,
            "joined_rows": len(merged_df)
        }

        return merged_df, structural_audit

    def audit_missingness(self, df: pd.DataFrame) -> Dict[str, Any]:
        """
        Validates missing value counts, percentages, and verifies consistency
        with missingness indicator columns.
        """
        missing_report = {}
        unauthorized_nans = []
        indicator_inconsistencies = []

        for col in self.features_list:
            total_nans = int(df[col].isna().sum())
            pct_nans = round(total_nans / len(df) * 100.0, 2) if len(df) > 0 else 0.0

            # Check if missingness indicator column exists
            is_missing_col = f"{col}_is_missing"
            missing_reason_col = f"{col}_missing_reason"

            has_is_missing = is_missing_col in df.columns
            has_missing_reason = missing_reason_col in df.columns

            # Check for unauthorized NaNs (NaN present but indicator is missing or False)
            if total_nans > 0:
                if not has_is_missing:
                    unauthorized_nans.append(col)
                else:
                    # Find rows where value is NaN but is_missing is False
                    bad_rows = df[df[col].isna() & (df[is_missing_col] == False)]
                    if not bad_rows.empty:
                        indicator_inconsistencies.append({
                            "feature": col,
                            "reason": "NaN present but is_missing is False",
                            "affected_count": len(bad_rows)
                        })

            # Check indicator consistency (is_missing is True but value is NOT NaN)
            if has_is_missing:
                bad_rows = df[df[col].notna() & (df[is_missing_col] == True)]
                if not bad_rows.empty:
                    indicator_inconsistencies.append({
                        "feature": col,
                        "reason": "is_missing is True but value is not NaN",
                        "affected_count": len(bad_rows)
                    })

            # Check missing reason validity
            if has_missing_reason and total_nans > 0:
                valid_reasons = {"NA", "NOT_COLLECTED", "NO_ACTIVITY", "COLLECTION_FAILURE"}
                bad_reasons = df[df[col].isna() & ~df[missing_reason_col].isin(valid_reasons)]
                if not bad_reasons.empty:
                    indicator_inconsistencies.append({
                        "feature": col,
                        "reason": f"Invalid missing reason value(s): {bad_reasons[missing_reason_col].unique()}",
                        "affected_count": len(bad_reasons)
                    })

            missing_report[col] = {
                "missing_count": total_nans,
                "missing_percentage": pct_nans,
                "has_is_missing": has_is_missing,
                "has_missing_reason": has_missing_reason
            }

        return {
            "features_missingness": missing_report,
            "unauthorized_nans": unauthorized_nans,
            "indicator_inconsistencies": indicator_inconsistencies
        }

    def audit_duplicates(self, df: pd.DataFrame) -> Dict[str, Any]:
        """Scans for duplicate rows, windows, and feature vector collisions."""
        # 1. Resource/window combinations duplicates
        res_win_dups = int(df.duplicated(subset=["resource_id", "window_end_time"]).sum())
        
        # 2. Duplicate feature vectors
        feat_vector_dups = int(df.duplicated(subset=self.features_list).sum())

        return {
            "duplicate_resource_window_keys": res_win_dups,
            "duplicate_feature_vectors": feat_vector_dups
        }

    def audit_labels(self, df: pd.DataFrame) -> Dict[str, Any]:
        """Audits target profile distribution, regressions ranges, and skewness."""
        # 1. Utilization Profile Distribution
        profile_counts = df["utilization_profile"].value_counts().to_dict()
        profile_ratios = (df["utilization_profile"].value_counts(normalize=True) * 100.0).to_dict()
        
        # 2. Optimization Potential stats
        opt_stats = calculate_numeric_stats(df["optimization_potential"])
        opt_dist = calculate_distribution_metrics(df["optimization_potential"])
        opt_out_of_bounds = int(((df["optimization_potential"] < 0.0) | (df["optimization_potential"] > 1.0)).sum())

        # 3. Performance Risk stats
        risk_stats = calculate_numeric_stats(df["performance_risk"])
        risk_dist = calculate_distribution_metrics(df["performance_risk"])
        risk_out_of_bounds = int(((df["performance_risk"] < 0.0) | (df["performance_risk"] > 1.0)).sum())

        return {
            "utilization_profile": {
                "counts": {k: int(v) for k, v in profile_counts.items()},
                "ratios_pct": {k: round(float(v), 2) for k, v in profile_ratios.items()}
            },
            "optimization_potential": {
                "stats": opt_stats,
                "distribution": opt_dist,
                "out_of_bounds_count": opt_out_of_bounds
            },
            "performance_risk": {
                "stats": risk_stats,
                "distribution": risk_dist,
                "out_of_bounds_count": risk_out_of_bounds
            }
        }
