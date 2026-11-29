import os
import json
import math
import pandas as pd
from abc import ABC, abstractmethod
from datetime import datetime, timedelta, timezone
from typing import List, Dict, Any, Tuple
from sqlalchemy.orm import Session
from app.ml.config import LabelConfig
from app.models import CloudResource, ProcessedMetric, TelemetryMetric

class LabelValidationError(Exception):
    pass

class BaseLabeler(ABC):
    def __init__(self, db: Session, config: LabelConfig):
        """
        Initializes the base labeler with a DB session and configuration.
        """
        self.db = db
        self.config = config

    @abstractmethod
    def get_service_type(self) -> str:
        pass

    @abstractmethod
    def get_approved_profiles(self) -> List[str]:
        pass

    @abstractmethod
    def calculate_labels(self, resource: CloudResource, start_t: datetime, end_t: datetime) -> Dict[str, Any]:
        """
        Calculates Utilization Profile, Optimization Potential, and Performance Risk
        for the given resource in the lookforward evaluation window [start_t, end_t].
        """
        pass

    def _get_timedelta(self, val: int, unit: str) -> timedelta:
        unit_lower = unit.lower()
        if "day" in unit_lower:
            return timedelta(days=val)
        elif "hour" in unit_lower:
            return timedelta(hours=val)
        elif "week" in unit_lower:
            return timedelta(weeks=val)
        else:
            raise ValueError(f"Unsupported time unit '{unit}'. Use 'hours', 'days', or 'weeks'.")

    def get_expected_metrics_count(self) -> int:
        """Calculates expected hourly metrics count in the evaluation window."""
        window_size = self._get_timedelta(self.config.label_evaluation_window_value, self.config.label_evaluation_window_unit)
        # Assuming hourly collection cadence
        total_hours = window_size.total_seconds() / 3600.0
        return int(total_hours)

    @staticmethod
    def check_coverage(db: Session, resource_id: str, start_t: datetime, end_t: datetime, expected_count: int, min_coverage: float) -> Tuple[bool, float]:
        actual_count = db.query(TelemetryMetric).filter(
            TelemetryMetric.resource_id == resource_id,
            TelemetryMetric.timestamp >= start_t,
            TelemetryMetric.timestamp <= end_t
        ).distinct(TelemetryMetric.timestamp).count()

        coverage = actual_count / expected_count if expected_count > 0 else 0.0
        return coverage >= min_coverage, coverage

    def verify_features_metadata(self, features_path: str, expected_feature_ver: str, expected_dataset_ver: str) -> None:
        """Loads and asserts that features metadata version matches config."""
        meta_path = features_path.replace(".csv", "_metadata.json").replace(".parquet", "_metadata.json")
        if not os.path.exists(meta_path):
            raise LabelValidationError(f"Companion metadata JSON file not found: {meta_path}")

        with open(meta_path, "r") as f:
            meta_json = json.load(f)

        feat_ver = meta_json.get("feature_version")
        ds_ver = meta_json.get("dataset_version")

        if feat_ver != expected_feature_ver:
            raise LabelValidationError(
                f"Feature version mismatch! Features dataset has version '{feat_ver}', "
                f"but configuration expected '{expected_feature_ver}'."
            )
        if ds_ver != expected_dataset_ver:
            raise LabelValidationError(
                f"Dataset version mismatch! Features dataset has version '{ds_ver}', "
                f"but configuration expected '{expected_dataset_ver}'."
            )
        print(f"[OK] Verified features metadata. Version matching: Feature={feat_ver}, Dataset={ds_ver}")

    def generate_labels(self, features_path: str, expected_feature_ver: str = "1.0.0", expected_dataset_ver: str = "1.0.0", split: str = "train") -> dict:
        """
        Loads the features dataset, calculates labels over lookforward windows,
        validates results, logs distributions, and exports standalone labels.
        """
        # 1. Verification of metadata version compatibility
        self.verify_features_metadata(features_path, expected_feature_ver, expected_dataset_ver)

        # Load dataset
        if features_path.endswith(".csv"):
            df_features = pd.read_csv(features_path)
        elif features_path.endswith(".parquet"):
            df_features = pd.read_parquet(features_path)
        else:
            raise ValueError("Unsupported features format. Must be .csv or .parquet")

        if df_features.empty:
            raise LabelValidationError("The features dataset is empty. Cannot generate labels.")

        label_rows = []
        
        # Track exclusions
        exclusion_counts = {
            "resource_terminated_early": 0,
            "insufficient_telemetry_coverage": 0,
            "missing_critical_telemetry": 0
        }
        total_samples = len(df_features)

        window_size = self._get_timedelta(self.config.label_evaluation_window_value, self.config.label_evaluation_window_unit)
        expected_count = self.get_expected_metrics_count()

        for idx, row in df_features.iterrows():
            resource_id = row["resource_id"]
            window_end_str = row["window_end_time"]
            
            # Parse window_end_time to UTC datetime
            window_end_t = datetime.fromisoformat(window_end_str)
            if window_end_t.tzinfo is None:
                window_end_t = window_end_t.replace(tzinfo=timezone.utc)
                
            future_start_t = window_end_t
            future_end_t = window_end_t + window_size

            # Fetch resource details
            resource = self.db.query(CloudResource).filter(
                CloudResource.resource_id == resource_id
            ).first()

            if not resource:
                # If resource is missing from DB, we exclude it
                exclusion_counts["resource_terminated_early"] += 1
                continue

            # Check early termination
            is_terminated = False
            if resource.state == "terminated" or resource.state == "deleted":
                term_str = (resource.service_metadata or {}).get("terminated_at")
                if term_str:
                    term_t = datetime.fromisoformat(term_str)
                    if term_t.tzinfo is None:
                        term_t = term_t.replace(tzinfo=timezone.utc)
                    if term_t < future_end_t:
                        is_terminated = True

            if is_terminated:
                exclusion_counts["resource_terminated_early"] += 1
                continue

            # Evaluate Telemetry Coverage using the shared single source of truth helper
            is_sufficient, coverage = BaseLabeler.check_coverage(
                self.db,
                resource_id,
                future_start_t,
                future_end_t,
                expected_count,
                self.config.min_future_telemetry_coverage
            )

            if not is_sufficient:
                exclusion_counts["insufficient_telemetry_coverage"] += 1
                continue

            # Telemetry is sufficient, run calculation rules
            try:
                labels = self.calculate_labels(resource, future_start_t, future_end_t)
                if labels is None:
                    exclusion_counts["missing_critical_telemetry"] += 1
                    continue
            except ValueError:
                exclusion_counts["missing_critical_telemetry"] += 1
                continue
            
            # Map standard output fields
            label_rows.append({
                "resource_id": resource_id,
                "window_end_time": window_end_str,
                "utilization_profile": labels["utilization_profile"],
                "optimization_potential": labels["optimization_potential"],
                "performance_risk": labels["performance_risk"],
                "label_version": self.config.label_version,
                "label_generation_timestamp": datetime.now(timezone.utc).isoformat(),
                "label_generation_method": self.config.label_generation_method
            })

        df_labels = pd.DataFrame(label_rows)

        # 2. Hard validation checks (Fail fast)
        self.validate_labels(df_features, df_labels)

        # 3. Non-blocking validation / distribution reporting
        self.report_label_distributions(df_labels, exclusion_counts, total_samples)

        # 4. Standalone Export
        export_path = self.export_labels(df_labels, split, exclusion_counts, total_samples)

        return {
            "status": "success",
            "file_path": export_path,
            "total_samples": total_samples,
            "labeled_samples": len(df_labels),
            "excluded_samples": sum(exclusion_counts.values())
        }

    def validate_labels(self, df_features: pd.DataFrame, df_labels: pd.DataFrame) -> None:
        """Performs strict checks on the label dataset."""
        if df_labels.empty:
            # Empty is valid during mock testing, but if records are present, validate them
            return

        expected_columns = [
            "resource_id", "window_end_time", "utilization_profile", 
            "optimization_potential", "performance_risk", "label_version", 
            "label_generation_timestamp", "label_generation_method"
        ]

        # Check Columns
        for col in expected_columns:
            if col not in df_labels.columns:
                raise LabelValidationError(f"Label dataset is missing expected column: {col}")

        # Check NaN / Null
        null_counts = df_labels.isnull().sum()
        for col in ["utilization_profile", "optimization_potential", "performance_risk"]:
            if null_counts[col] > 0:
                raise LabelValidationError(f"Null values detected in label column: {col}")

        # Range checks on regressions
        if not df_labels["optimization_potential"].between(0.0, 1.0).all():
            wrong_vals = df_labels[~df_labels["optimization_potential"].between(0.0, 1.0)]["optimization_potential"].tolist()
            raise LabelValidationError(f"Optimization Potential out of bounds [0.0 - 1.0]: {wrong_vals}")

        if not df_labels["performance_risk"].between(0.0, 1.0).all():
            wrong_vals = df_labels[~df_labels["performance_risk"].between(0.0, 1.0)]["performance_risk"].tolist()
            raise LabelValidationError(f"Performance Risk out of bounds [0.0 - 1.0]: {wrong_vals}")

        # Class categorical checking
        valid_classes = self.get_approved_profiles()
        invalid_classes = df_labels[~df_labels["utilization_profile"].isin(valid_classes)]["utilization_profile"].unique()
        if len(invalid_classes) > 0:
            raise LabelValidationError(f"Invalid Utilization Profile classes detected: {invalid_classes}. Valid classes: {valid_classes}")

        # Join Verification
        # Check that every label row maps back to a unique feature row
        merged = pd.merge(
            df_labels[["resource_id", "window_end_time"]],
            df_features[["resource_id", "window_end_time"]],
            on=["resource_id", "window_end_time"],
            how="left",
            indicator=True
        )
        unmatched = merged[merged["_merge"] == "left_only"]
        if not unmatched.empty:
            raise LabelValidationError(f"Join integrity violation! Label rows do not map to feature dataset: {unmatched.head(5).to_dict(orient='records')}")

    def report_label_distributions(self, df_labels: pd.DataFrame, exclusion_counts: dict, total_samples: int) -> None:
        """Calculates and logs label distribution statistics to detect skews."""
        print("\n--- Non-Blocking Validation: Label Distributions ---")
        if df_labels.empty:
            print("No labels generated. Skipping distribution report.")
            return

        labeled_count = len(df_labels)
        print(f"Total processed samples: {total_samples}")
        print(f"Successfully labeled: {labeled_count} ({labeled_count / total_samples * 100.0:.2f}%)")
        print(f"Excluded: {sum(exclusion_counts.values())} samples")
        for k, v in exclusion_counts.items():
            print(f"  - Exclusion reason '{k}': {v} samples")

        # Categorical distribution
        print("\nUtilization Profile Distribution:")
        class_counts = df_labels["utilization_profile"].value_counts()
        for cls, count in class_counts.items():
            ratio = count / labeled_count
            print(f"  - {cls}: {count} ({ratio * 100.0:.2f}%)")

        # Regression summaries
        for col in ["optimization_potential", "performance_risk"]:
            desc = df_labels[col].describe()
            print(f"\n{col.replace('_', ' ').title()} Summary:")
            print(f"  - Mean: {desc['mean']:.4f}")
            print(f"  - Std Dev: {desc['std']:.4f}")
            print(f"  - Min: {desc['min']:.4f}")
            print(f"  - Max: {desc['max']:.4f}")
            print(f"  - P50 (Median): {desc['50%']:.4f}")
        print("----------------------------------------------------\n")

    def export_labels(self, df_labels: pd.DataFrame, split: str, exclusion_counts: dict, total_samples: int) -> str:
        """Exports standalone labels dataset and generates sidecar JSON metadata."""
        os.makedirs(self.config.output_location, exist_ok=True)
        
        filename = f"labels_{self.get_service_type()}_{split}.csv"
        filepath = os.path.join(self.config.output_location, filename)
        
        # Save CSV
        df_labels.to_csv(filepath, index=False)
        
        # Save Parquet as well
        parquet_filepath = filepath.replace(".csv", ".parquet")
        df_labels.to_parquet(parquet_filepath, engine="pyarrow", index=False)
        
        # Write metadata JSON companion file
        meta_filepath = filepath.replace(".csv", "_metadata.json")
        
        # Build schema type dict
        schema_dict = {col: str(df_labels[col].dtype) for col in df_labels.columns}
        
        # Non-blocking distribution report mapping to record in JSON metadata
        profile_distribution = df_labels["utilization_profile"].value_counts().to_dict()
        profile_ratios = (df_labels["utilization_profile"].value_counts(normalize=True) * 100.0).to_dict()
        
        opt_summary = df_labels["optimization_potential"].describe().to_dict()
        risk_summary = df_labels["performance_risk"].describe().to_dict()

        metadata_content = {
            "label_version": self.config.label_version,
            "label_generation_timestamp": datetime.now(timezone.utc).isoformat(),
            "label_generation_method": self.config.label_generation_method,
            "service_type": self.get_service_type(),
            "dataset_split": split,
            "row_count": len(df_labels),
            "label_schema": schema_dict,
            "exclusion_metrics": {
                "total_samples_processed": total_samples,
                "samples_labeled": len(df_labels),
                "samples_excluded_insufficient_telemetry": sum(exclusion_counts.values()),
                "exclusion_reasons": exclusion_counts
            },
            "distribution_statistics": {
                "utilization_profile_counts": {k: int(v) for k, v in profile_distribution.items()},
                "utilization_profile_ratios_pct": {k: round(float(v), 2) for k, v in profile_ratios.items()},
                "optimization_potential": {k: float(v) if not math.isnan(v) else 0.0 for k, v in opt_summary.items()},
                "performance_risk": {k: float(v) if not math.isnan(v) else 0.0 for k, v in risk_summary.items()}
            }
        }
        
        with open(meta_filepath, "w") as f:
            json.dump(metadata_content, f, indent=2)
            
        return os.path.abspath(filepath)
