import os
import json
from abc import ABC, abstractmethod
from datetime import datetime, timedelta, timezone
from typing import List, Dict, Any, Tuple, Optional
from sqlalchemy.orm import Session
from app.ml.config import DatasetConfig, LabelConfig
from app.ml.metadata import DatasetMetadata
from app.ml.export.base_exporter import DatasetExporter
from app.models import CloudResource, ProcessedMetric, TelemetryMetric

class DatasetValidationError(Exception):
    pass

class BaseDatasetBuilder(ABC):
    def __init__(self, db: Session, config: DatasetConfig, exporter: DatasetExporter, label_config: Optional[LabelConfig] = None):
        """
        Initializes the base dataset builder with DB session, configuration, exporter, and shared label config.
        """
        self.db = db
        self.config = config
        self.exporter = exporter
        self.label_config = label_config or LabelConfig()

    @abstractmethod
    def get_service_type(self) -> str:
        pass

    @abstractmethod
    def get_features_list(self) -> List[str]:
        pass

    @abstractmethod
    def extract_window_features(self, resource: CloudResource, start_time: datetime, end_time: datetime) -> Dict[str, Any]:
        """
        Calculates all engineered features for a single resource within an observation window.
        Must be implemented by service-specific builders.
        """
        pass

    def fetch_active_resources(self) -> List[CloudResource]:
        """Queries active resources for the specific service type."""
        return self.db.query(CloudResource).filter(
            CloudResource.resource_type == self.get_service_type()
        ).order_by(CloudResource.resource_id.asc()).all()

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

    def generate_observation_windows(self, resource_id: str, T_min: datetime, T_max: datetime) -> List[Tuple[datetime, datetime]]:
        """
        Generates sliding window boundaries.
        Preventing temporal leakage: windows are generated only up to T_max,
        and features inside window i are computed strictly using telemetry within [start, end].
        """
        window_size = self._get_timedelta(self.config.observation_window_value, self.config.observation_window_unit)
        stride = self._get_timedelta(self.config.observation_stride_value, self.config.observation_stride_unit)

        windows = []
        current_end = T_max
        while current_end - window_size >= T_min:
            current_start = current_end - window_size
            windows.append((current_start, current_end))
            current_end -= stride
            
        windows.reverse()
        return windows

    def get_resource_telemetry_bounds(self, resource_id: str) -> Tuple[datetime, datetime]:
        """Fetches the min and max timestamp of telemetry for a resource."""
        # Cap query at end_time_anchor if specified for reproducibility
        anchor = None
        if hasattr(self.config, "end_time_anchor") and self.config.end_time_anchor:
            try:
                anchor = datetime.fromisoformat(self.config.end_time_anchor)
                if anchor.tzinfo is None:
                    anchor = anchor.replace(tzinfo=timezone.utc)
            except Exception:
                pass

        processed_query = self.db.query(ProcessedMetric.timestamp).filter(ProcessedMetric.instance_id == resource_id)
        if anchor:
            processed_query = processed_query.filter(ProcessedMetric.timestamp <= anchor)
        bounds = processed_query.order_by(ProcessedMetric.timestamp.asc()).all()
        
        if not bounds:
            telemetry_query = self.db.query(TelemetryMetric.timestamp).filter(TelemetryMetric.resource_id == resource_id)
            if anchor:
                telemetry_query = telemetry_query.filter(TelemetryMetric.timestamp <= anchor)
            bounds = telemetry_query.order_by(TelemetryMetric.timestamp.asc()).all()

        if not bounds:
            raise ValueError(f"No telemetry found for resource {resource_id}.")

        t_min = bounds[0][0]
        t_max = bounds[-1][0]
        
        if t_min.tzinfo is None:
            t_min = t_min.replace(tzinfo=timezone.utc)
        if t_max.tzinfo is None:
            t_max = t_max.replace(tzinfo=timezone.utc)
            
        return t_min, t_max

    def generate_dataset(self, split: str) -> dict:
        """
        Main workflow mapping resources, generating windows, performing feature calculations,
        validating, and exporting.
        """
        split = split.lower()
        if split not in ["train", "validation", "test"]:
            raise ValueError(f"Invalid split name '{split}'. Use 'train', 'validation', or 'test'.")

        resources = self.fetch_active_resources()
        if not resources:
            raise DatasetValidationError(f"No resources found for service type '{self.get_service_type()}'.")

        # Filter for valid resources that have enough telemetry span to generate at least 1 window
        valid_resources = []
        window_size = self._get_timedelta(self.config.observation_window_value, self.config.observation_window_unit)
        for res in resources:
            try:
                t_min, t_max = self.get_resource_telemetry_bounds(res.resource_id)
                if t_max - t_min >= window_size:
                    valid_resources.append(res)
            except ValueError:
                continue

        if not valid_resources:
            raise DatasetValidationError(f"No valid resources with sufficient telemetry span found for service type '{self.get_service_type()}'.")

        split_strategy = "resource_based"
        is_fallback = False
        fallback_reason = ""
        
        # Enforce minimum resource count of 3 for disjoint splits
        if len(valid_resources) < 3:
            raise DatasetValidationError(
                f"Minimum unique resource count (3) not met to perform disjoint train/validation/test splits. "
                f"Got {len(valid_resources)} resources for service type '{self.get_service_type()}'."
            )

        unique_ids = sorted(list(set([r.resource_id for r in valid_resources])))
        
        # Deterministic shuffle using seed 42
        import random
        random.Random(42).shuffle(unique_ids)

        n = len(unique_ids)
        # Non-empty split math
        n_val = max(1, round(0.15 * n))
        n_test = max(1, round(0.15 * n))
        n_train = n - n_val - n_test

        train_ids = set(unique_ids[:n_train])
        val_ids = set(unique_ids[n_train:n_train + n_val])
        test_ids = set(unique_ids[n_train + n_val:])

        if split == "train":
            split_resources = [r for r in valid_resources if r.resource_id in train_ids]
        elif split == "validation":
            split_resources = [r for r in valid_resources if r.resource_id in val_ids]
        else:
            split_resources = [r for r in valid_resources if r.resource_id in test_ids]

        dataset_rows = []
        for res in split_resources:
            try:
                t_min, t_max = self.get_resource_telemetry_bounds(res.resource_id)
                windows = self.generate_observation_windows(res.resource_id, t_min, t_max)
                for start_t, end_t in windows:
                    # Calculate future lookforward range
                    future_start_t = end_t
                    future_end_t = end_t + self._get_timedelta(
                        self.label_config.label_evaluation_window_value,
                        self.label_config.label_evaluation_window_unit
                    )
                    expected_count = int((future_end_t - future_start_t).total_seconds() / 3600.0)

                    # Reuse shared source of truth coverage constraint
                    from app.ml.labels.base_labeler import BaseLabeler
                    is_sufficient, _ = BaseLabeler.check_coverage(
                        self.db,
                        res.resource_id,
                        future_start_t,
                        future_end_t,
                        expected_count,
                        self.label_config.min_future_telemetry_coverage
                    )

                    if not is_sufficient:
                        continue

                    # Verify that the labeler can successfully calculate labels (prevents missing_critical_telemetry orphans)
                    from app.ml.labels.registry import LabelRegistry
                    try:
                        labeler_cls = LabelRegistry.get_labeler(self.get_service_type())
                        labeler_inst = labeler_cls(self.db, self.label_config)
                        labels = labeler_inst.calculate_labels(res, future_start_t, future_end_t)
                        if labels is None:
                            continue
                    except Exception:
                        continue

                    row = self.extract_window_features(res, start_t, end_t)
                    row["resource_id"] = res.resource_id
                    row["window_start_time"] = start_t.isoformat()
                    row["window_end_time"] = end_t.isoformat()
                    dataset_rows.append(row)
            except ValueError:
                continue

        # Run Validation Pipeline
        self.validate_dataset(dataset_rows, split, split_strategy, valid_resources)

        # Prepare Metadata
        metadata = DatasetMetadata(
            dataset_version=self.config.dataset_version,
            feature_version=self.config.feature_version,
            dataset_schema_version="1.0.0",
            generation_timestamp=datetime.now(timezone.utc),
            observation_window_value=self.config.observation_window_value,
            observation_window_unit=self.config.observation_window_unit,
            observation_stride_value=self.config.observation_stride_value,
            observation_stride_unit=self.config.observation_stride_unit,
            dataset_split=split,
            service_type=self.get_service_type(),
            row_count=len(dataset_rows),
            feature_count=len(self.get_features_list()),
            features_list=self.get_features_list(),
            label_columns=[]
        )

        metadata.dataset_schema = {}
        
        # Export dataset
        export_path = self.exporter.export(dataset_rows, self.config, metadata)

        # Update JSON metadata file with split strategy information
        meta_filepath = export_path.replace(".csv", "_metadata.json").replace(".parquet", "_metadata.json")
        if os.path.exists(meta_filepath):
            with open(meta_filepath, "r") as f:
                meta_json = json.load(f)
            meta_json["split_strategy_used"] = split_strategy
            meta_json["split_strategy_fallback"] = is_fallback
            meta_json["split_strategy_fallback_reason"] = fallback_reason
            with open(meta_filepath, "w") as f:
                json.dump(meta_json, f, indent=2)

        return {
            "status": "success",
            "file_path": export_path,
            "row_count": len(dataset_rows),
            "split": split,
            "split_strategy": split_strategy,
            "is_fallback": is_fallback
        }

    def validate_dataset(self, dataset: List[Dict[str, Any]], split: str, split_strategy: str, resources: List[CloudResource]) -> None:
        """Runs the validation rules on the dataset. Fails fast."""
        if not dataset:
            return

        expected_columns = self.get_features_list() + ["resource_id", "window_start_time", "window_end_time"]
        
        # 1. Schema Consistency
        for idx, row in enumerate(dataset):
            missing_cols = [col for col in expected_columns if col not in row]
            if missing_cols:
                raise DatasetValidationError(f"Row {idx} is missing expected columns: {missing_cols}")

        # 2. Duplicate observation window checks per resource
        seen_keys = set()
        for idx, row in enumerate(dataset):
            key = (row["resource_id"], row["window_end_time"])
            if key in seen_keys:
                raise DatasetValidationError(f"Duplicate observation window found for resource {row['resource_id']} at {row['window_end_time']}")
            seen_keys.add(key)

        # 3. Missingness Consistency
        for idx, row in enumerate(dataset):
            for col in self.get_features_list():
                if col.endswith("_is_missing"):
                    base_feature = col.replace("_is_missing", "")
                    if base_feature in row:
                        val = row[base_feature]
                        is_missing = row[col]
                        # If is_missing is True, base feature must be None
                        if is_missing and val is not None:
                            raise DatasetValidationError(
                                f"Missingness inconsistency in row {idx}: "
                                f"{col} is True, but {base_feature} has value {val}"
                            )

        # 4. Split Integrity
        if split_strategy == "resource_based":
            # Reconstruct disjoint slices matching generate_dataset
            unique_ids = sorted(list(set([r.resource_id for r in resources])))
            import random
            random.Random(42).shuffle(unique_ids)

            n = len(unique_ids)
            n_val = max(1, round(0.15 * n))
            n_test = max(1, round(0.15 * n))
            n_train = n - n_val - n_test

            train_ids = set(unique_ids[:n_train])
            val_ids = set(unique_ids[n_train:n_train + n_val])
            test_ids = set(unique_ids[n_train + n_val:])
            
            current_ids = {row["resource_id"] for row in dataset}
            if split == "train":
                overlap = current_ids.intersection(val_ids.union(test_ids))
            elif split == "validation":
                overlap = current_ids.intersection(train_ids.union(test_ids))
            else:
                overlap = current_ids.intersection(train_ids.union(val_ids))
                
            if overlap:
                raise DatasetValidationError(f"Split integrity violation: resource IDs {overlap} leak across partitions.")
