import math
from datetime import datetime, timezone
from typing import List, Dict, Any
from app.ml.dataset.base_builder import BaseDatasetBuilder
from app.ml.registry import DatasetRegistry
from app.models import CloudResource, ProcessedMetric, TelemetryMetric

class LambdaDatasetBuilder(BaseDatasetBuilder):
    def get_service_type(self) -> str:
        return "lambda"

    def get_features_list(self) -> List[str]:
        return [
            "invocations_sum",
            "duration_ms_mean", "duration_ms_max", "duration_ms_std", "duration_ms_p95",
            "errors_sum", "error_rate_mean",
            "invocations_trend_slope",
            "consecutive_idle_hours",
            "active_hours_ratio",
            "error_spike_frequency",
            "allocated_memory_mb", "timeout", "runtime", "architecture", "resource_age_days",
            "lambda_idle_missing"
        ]

    def extract_window_features(self, resource: CloudResource, start_time: datetime, end_time: datetime) -> Dict[str, Any]:
        # 1. Fetch metrics from ProcessedMetric (Invocations is cpu_utilization, Duration is network_total_mb)
        metrics = self.db.query(ProcessedMetric).filter(
            ProcessedMetric.instance_id == resource.resource_id,
            ProcessedMetric.timestamp >= start_time,
            ProcessedMetric.timestamp <= end_time
        ).order_by(ProcessedMetric.timestamp.asc()).all()

        inv_vals = [m.cpu_utilization for m in metrics if m.cpu_utilization is not None]
        dur_vals = [m.network_total_mb for m in metrics if m.network_total_mb is not None]

        # 2. Fetch raw Lambda metrics (Errors)
        err_metrics = self.db.query(TelemetryMetric).filter(
            TelemetryMetric.resource_id == resource.resource_id,
            TelemetryMetric.metric_name == "Errors",
            TelemetryMetric.timestamp >= start_time,
            TelemetryMetric.timestamp <= end_time
        ).all()
        err_vals = [m.metric_value for m in err_metrics if m.metric_value is not None]

        # Calculate Invocations
        invocations_sum = sum(inv_vals) if inv_vals else 0.0

        # Apply deterministic rules for NO_ACTIVITY
        if invocations_sum == 0.0:
            duration_mean = None
            duration_max = None
            duration_std = 0.0
            duration_p95 = None
            errors_sum = 0.0  # Rule A: count/volume metrics set to 0.0
            error_rate_mean = None  # Rule B: duration/performance/rates set to NaN
        else:
            n_dur = len(dur_vals)
            duration_mean = sum(dur_vals) / n_dur if n_dur > 0 else None
            duration_max = max(dur_vals) if n_dur > 0 else None
            duration_var = sum((x - duration_mean) ** 2 for x in dur_vals) / n_dur if n_dur > 1 else 0.0
            duration_std = math.sqrt(duration_var) if n_dur > 1 else 0.0
            duration_p95 = sorted(dur_vals)[int(0.95 * n_dur)] if n_dur > 0 else None
            
            errors_sum = sum(err_vals) if err_vals else 0.0
            error_rate_mean = (errors_sum / invocations_sum * 100.0)

        # Invocations trend slope
        n_inv = len(inv_vals)
        if n_inv >= 2:
            inv_mean = sum(inv_vals) / n_inv
            x_mean = (n_inv - 1) / 2.0
            num = sum((i - x_mean) * (inv_vals[i] - inv_mean) for i in range(n_inv))
            den = sum((i - x_mean) ** 2 for i in range(n_inv))
            inv_slope = num / den if den != 0 else 0.0
        else:
            inv_slope = 0.0

        # Consecutive idle hours (0 invocations)
        consecutive_idle_hours = 0
        curr_idle = 0
        for m in metrics:
            if m.cpu_utilization == 0:
                curr_idle += 1
                consecutive_idle_hours = max(consecutive_idle_hours, curr_idle)
            else:
                curr_idle = 0

        # Active hours ratio
        active_hours = sum(1 for x in inv_vals if x > 0.0)
        active_hours_ratio = active_hours / n_inv if n_inv > 0 else None
        
        # Error spikes frequency (hours where errors > 0)
        error_spike_frequency = sum(1 for x in err_vals if x > 0.0)

        # Configuration features
        metadata = resource.service_metadata or {}
        allocated_memory_mb = float(metadata.get("memory_size", 128.0))
        timeout = float(metadata.get("timeout", 3.0))
        runtime = str(metadata.get("runtime", "unknown"))
        
        # Determine architecture dynamically from service metadata
        architecture = str(metadata.get("architecture", "x86_64"))
        
        launch_time = resource.launch_time or datetime.now(timezone.utc)
        if launch_time.tzinfo is None:
            launch_time = launch_time.replace(tzinfo=timezone.utc)
        resource_age_days = max(0.0, (end_time - launch_time).total_seconds() / 86400.0)

        return {
            "invocations_sum": invocations_sum,
            "duration_ms_mean": duration_mean,
            "duration_ms_max": duration_max,
            "duration_ms_std": duration_std,
            "duration_ms_p95": duration_p95,
            "errors_sum": errors_sum,
            "error_rate_mean": error_rate_mean,
            "invocations_trend_slope": inv_slope,
            "consecutive_idle_hours": consecutive_idle_hours,
            "active_hours_ratio": active_hours_ratio,
            "error_spike_frequency": error_spike_frequency,
            "allocated_memory_mb": allocated_memory_mb,
            "timeout": timeout,
            "runtime": runtime,
            "architecture": architecture,
            "resource_age_days": round(resource_age_days, 2),
            "lambda_idle_missing": (invocations_sum == 0.0)
        }

# Register the builder
DatasetRegistry.register("lambda", LambdaDatasetBuilder)
