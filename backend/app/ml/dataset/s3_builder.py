import math
from datetime import datetime, timezone
from typing import List, Dict, Any
from app.ml.dataset.base_builder import BaseDatasetBuilder
from app.ml.registry import DatasetRegistry
from app.models import CloudResource, ProcessedMetric, TelemetryMetric

class S3DatasetBuilder(BaseDatasetBuilder):
    def get_service_type(self) -> str:
        return "s3"

    def get_features_list(self) -> List[str]:
        return [
            "bucket_size_mb_mean", "bucket_size_mb_max", "bucket_size_mb_std", "bucket_size_mb_var",
            "objects_count_mean", "objects_count_max", "objects_count_std", "objects_count_var",
            "bucket_size_trend_slope", "consecutive_empty_days",
            "api_requests_mean", "api_requests_max", "api_requests_sum", "api_requests_trend_slope",
            "active_days_ratio", "inactive_days_ratio",
            "region", "resource_age_days",
            "api_requests_is_missing", "api_requests_missing_reason"
        ]

    def extract_window_features(self, resource: CloudResource, start_time: datetime, end_time: datetime) -> Dict[str, Any]:
        # 1. Fetch S3 metrics from ProcessedMetric (object count is cpu_utilization, size MB is network_total_mb)
        metrics = self.db.query(ProcessedMetric).filter(
            ProcessedMetric.instance_id == resource.resource_id,
            ProcessedMetric.timestamp >= start_time,
            ProcessedMetric.timestamp <= end_time
        ).order_by(ProcessedMetric.timestamp.asc()).all()

        size_vals = [m.network_total_mb for m in metrics if m.network_total_mb is not None]
        obj_vals = [m.cpu_utilization for m in metrics if m.cpu_utilization is not None]

        # 2. Fetch raw S3 APIRequests metrics
        api_metrics = self.db.query(TelemetryMetric).filter(
            TelemetryMetric.resource_id == resource.resource_id,
            TelemetryMetric.metric_name == "APIRequests",
            TelemetryMetric.timestamp >= start_time,
            TelemetryMetric.timestamp <= end_time
        ).all()
        api_vals = [m.metric_value for m in api_metrics if m.metric_value is not None]

        total_api_count = self.db.query(TelemetryMetric).filter(
            TelemetryMetric.resource_id == resource.resource_id,
            TelemetryMetric.metric_name == "APIRequests"
        ).count()

        # Calculate Bucket Size Stats
        n_size = len(size_vals)
        size_mean = sum(size_vals) / n_size if n_size > 0 else None
        size_max = max(size_vals) if n_size > 0 else None
        size_var = sum((x - size_mean) ** 2 for x in size_vals) / n_size if n_size > 1 else 0.0
        size_std = math.sqrt(size_var) if n_size > 1 else 0.0

        # Calculate Object Count Stats
        n_obj = len(obj_vals)
        obj_mean = sum(obj_vals) / n_obj if n_obj > 0 else None
        obj_max = max(obj_vals) if n_obj > 0 else None
        obj_var = sum((x - obj_mean) ** 2 for x in obj_vals) / n_obj if n_obj > 1 else 0.0
        obj_std = math.sqrt(obj_var) if n_obj > 1 else 0.0

        # S3 Size trend slope
        if n_size >= 2:
            x_mean = (n_size - 1) / 2.0
            num = sum((i - x_mean) * (size_vals[i] - size_mean) for i in range(n_size))
            den = sum((i - x_mean) ** 2 for i in range(n_size))
            size_slope = num / den if den != 0 else 0.0
        else:
            size_slope = 0.0

        # Consecutive empty days (objects = 0 or size = 0)
        consecutive_empty_hours = 0
        curr_empty = 0
        for m in metrics:
            is_empty = (m.cpu_utilization == 0 or m.network_total_mb == 0)
            if is_empty:
                curr_empty += 1
                consecutive_empty_hours = max(consecutive_empty_hours, curr_empty)
            else:
                curr_empty = 0
        consecutive_empty_days = round(consecutive_empty_hours / 24.0, 2)

        # Active days ratio
        total_hours = len(metrics)
        active_hours = sum(1 for m in metrics if m.cpu_utilization > 0 and m.network_total_mb > 0)
        active_days_ratio = active_hours / total_hours if total_hours > 0 else None
        inactive_days_ratio = 1.0 - active_days_ratio if active_days_ratio is not None else None

        # Missingness Strategy for API Requests following deterministic rules
        if not api_vals:
            api_mean = None
            api_max = None
            
            # Determine if it's NO_ACTIVITY, NOT_COLLECTED, or COLLECTION_FAILURE
            is_empty_bucket = (obj_mean == 0.0 or size_mean == 0.0) if obj_mean is not None else True
            
            if total_api_count == 0:
                if is_empty_bucket:
                    api_requests_is_missing = True
                    api_requests_missing_reason = "NO_ACTIVITY"
                    api_requests_sum = 0.0  # Rule A: volume metrics set to 0.0
                else:
                    api_requests_is_missing = True
                    api_requests_missing_reason = "NOT_COLLECTED"
                    api_requests_sum = None
            else:
                if is_empty_bucket:
                    api_requests_is_missing = True
                    api_requests_missing_reason = "NO_ACTIVITY"
                    api_requests_sum = 0.0  # Rule A: volume metrics set to 0.0
                else:
                    api_requests_is_missing = True
                    api_requests_missing_reason = "COLLECTION_FAILURE"
                    api_requests_sum = None
            api_slope = 0.0
        else:
            api_mean = sum(api_vals) / len(api_vals)
            api_max = max(api_vals)
            api_requests_sum = sum(api_vals)
            api_requests_is_missing = False
            api_requests_missing_reason = "NA"
            
            # Slope calculation
            n_api = len(api_vals)
            if n_api >= 2:
                x_mean = (n_api - 1) / 2.0
                num = sum((i - x_mean) * (api_vals[i] - api_mean) for i in range(n_api))
                den = sum((i - x_mean) ** 2 for i in range(n_api))
                api_slope = num / den if den != 0 else 0.0
            else:
                api_slope = 0.0

        # S3 configuration details
        region = resource.region or "us-east-1"
        launch_time = resource.launch_time or datetime.now(timezone.utc)
        if launch_time.tzinfo is None:
            launch_time = launch_time.replace(tzinfo=timezone.utc)
        resource_age_days = max(0.0, (end_time - launch_time).total_seconds() / 86400.0)

        return {
            "bucket_size_mb_mean": size_mean,
            "bucket_size_mb_max": size_max,
            "bucket_size_mb_std": size_std,
            "bucket_size_mb_var": size_var,
            "objects_count_mean": obj_mean,
            "objects_count_max": obj_max,
            "objects_count_std": obj_std,
            "objects_count_var": obj_var,
            "bucket_size_trend_slope": size_slope,
            "consecutive_empty_days": consecutive_empty_days,
            "api_requests_mean": api_mean,
            "api_requests_max": api_max,
            "api_requests_sum": api_requests_sum,
            "api_requests_trend_slope": api_slope,
            "active_days_ratio": active_days_ratio,
            "inactive_days_ratio": inactive_days_ratio,
            "region": region,
            "resource_age_days": round(resource_age_days, 2),
            "api_requests_is_missing": api_requests_is_missing,
            "api_requests_missing_reason": api_requests_missing_reason
        }

# Register the builder
DatasetRegistry.register("s3", S3DatasetBuilder)
