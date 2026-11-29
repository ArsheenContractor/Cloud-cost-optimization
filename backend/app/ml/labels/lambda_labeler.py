import math
from datetime import datetime, timezone
from typing import List, Dict, Any
from app.ml.labels.base_labeler import BaseLabeler
from app.ml.labels.registry import LabelRegistry
from app.models import CloudResource, ProcessedMetric, TelemetryMetric

class LambdaLabeler(BaseLabeler):
    def get_service_type(self) -> str:
        return "lambda"

    def get_approved_profiles(self) -> List[str]:
        return ["Inactive", "Low_Utility", "Steady", "Bursty", "Cyclic"]

    def calculate_labels(self, resource: CloudResource, start_t: datetime, end_t: datetime) -> Dict[str, Any]:
        # 1. Fetch Lambda processed metrics
        metrics = self.db.query(ProcessedMetric).filter(
            ProcessedMetric.instance_id == resource.resource_id,
            ProcessedMetric.timestamp >= start_t,
            ProcessedMetric.timestamp <= end_t
        ).order_by(ProcessedMetric.timestamp.asc()).all()

        inv_vals = [m.cpu_utilization for m in metrics if m.cpu_utilization is not None]
        dur_vals = [m.network_total_mb for m in metrics if m.network_total_mb is not None]

        # 2. Fetch raw Lambda metrics (Errors, MemoryUtilization)
        err_metrics = self.db.query(TelemetryMetric).filter(
            TelemetryMetric.resource_id == resource.resource_id,
            TelemetryMetric.metric_name == "Errors",
            TelemetryMetric.timestamp >= start_t,
            TelemetryMetric.timestamp <= end_t
        ).all()
        err_vals = [m.metric_value for m in err_metrics if m.metric_value is not None]

        mem_metrics = self.db.query(TelemetryMetric).filter(
            TelemetryMetric.resource_id == resource.resource_id,
            TelemetryMetric.metric_name == "MemoryUtilization",
            TelemetryMetric.timestamp >= start_t,
            TelemetryMetric.timestamp <= end_t
        ).all()
        mem_vals = [m.metric_value for m in mem_metrics if m.metric_value is not None]

        invocations_sum = sum(inv_vals) if inv_vals else 0.0
        dur_max = max(dur_vals) if dur_vals else 0.0
        errors_sum = sum(err_vals) if err_vals else 0.0

        # Calculate Utilization Profile
        if invocations_sum == 0.0:
            profile = "Inactive"
        elif invocations_sum < 50.0:
            profile = "Low_Utility"
        else:
            n_inv = len(inv_vals)
            inv_mean = invocations_sum / n_inv if n_inv > 0 else 0.0
            inv_var = sum((x - inv_mean) ** 2 for x in inv_vals) / n_inv if n_inv > 1 else 0.0
            inv_std = math.sqrt(inv_var) if n_inv > 1 else 0.0
            
            if inv_mean > 0.0 and inv_std / inv_mean < 0.20:
                profile = "Steady"
            elif inv_mean > 0.0 and inv_std / inv_mean > 1.5:
                profile = "Bursty"
            else:
                profile = "Cyclic"

        # Calculate Configuration context
        metadata = resource.service_metadata or {}
        allocated_memory_mb = metadata.get("memory_size", 128)
        timeout_limit_sec = metadata.get("timeout", 3.0)

        # Calculate Optimization Potential (Inactive deletion only, active downsizing not handled by ML)
        if invocations_sum == 0.0:
            opt_potential = 1.0
        else:
            opt_potential = 0.0

        # Calculate Performance Risk (Weakest-Link Bottleneck Strategy based on timeout proximity and error rate)
        if invocations_sum == 0.0:
            perf_risk = 0.0
        else:
            dur_max_sec = dur_max / 1000.0
            r_timeout = dur_max_sec / timeout_limit_sec if timeout_limit_sec > 0 else 0.0
            
            # Error occurrence risk
            r_errors = min(1.0, errors_sum / 10.0)

            perf_risk = max(r_timeout, r_errors)

        return {
            "utilization_profile": profile,
            "optimization_potential": round(opt_potential, 4),
            "performance_risk": round(perf_risk, 4)
        }

# Register labeler
LabelRegistry.register("lambda", LambdaLabeler)
