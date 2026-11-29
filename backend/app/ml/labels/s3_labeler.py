import math
from datetime import datetime, timezone
from typing import List, Dict, Any
from app.ml.labels.base_labeler import BaseLabeler
from app.ml.labels.registry import LabelRegistry
from app.models import CloudResource, ProcessedMetric, TelemetryMetric

from app.services.pricing import S3_STANDARD_GB_RATE, S3_STANDARD_IA_GB_RATE, S3_GLACIER_GB_RATE

class S3Labeler(BaseLabeler):
    def get_service_type(self) -> str:
        return "s3"

    def get_approved_profiles(self) -> List[str]:
        return ["Inactive", "Low_Utility", "Steady", "Bursty", "Cyclic"]

    def calculate_labels(self, resource: CloudResource, start_t: datetime, end_t: datetime) -> Dict[str, Any]:
        # 1. Fetch S3 processed metrics
        metrics = self.db.query(ProcessedMetric).filter(
            ProcessedMetric.instance_id == resource.resource_id,
            ProcessedMetric.timestamp >= start_t,
            ProcessedMetric.timestamp <= end_t
        ).order_by(ProcessedMetric.timestamp.asc()).all()

        size_vals = [m.network_total_mb for m in metrics if m.network_total_mb is not None]
        obj_vals = [m.cpu_utilization for m in metrics if m.cpu_utilization is not None]

        # 2. Fetch raw S3 APIRequests
        api_metrics = self.db.query(TelemetryMetric).filter(
            TelemetryMetric.resource_id == resource.resource_id,
            TelemetryMetric.metric_name == "APIRequests",
            TelemetryMetric.timestamp >= start_t,
            TelemetryMetric.timestamp <= end_t
        ).all()
        api_vals = [m.metric_value for m in api_metrics if m.metric_value is not None]

        n_size = len(size_vals)
        size_mean = sum(size_vals) / n_size if n_size > 0 else 0.0
        obj_mean = sum(obj_vals) / n_size if n_size > 0 else 0.0
        api_sum = sum(api_vals) if api_vals else 0.0

        # Telemetry missingness guard: if bucket has storage activity but request metrics are missing, exclude it.
        if (size_mean > 0.0 or obj_mean > 0.0) and len(api_vals) == 0:
            return None

        # Calculate Utilization Profile
        if obj_mean == 0.0 or size_mean == 0.0:
            profile = "Inactive"
        elif api_sum == 0.0:
            profile = "Low_Utility"
        else:
            # Check volatility
            n_api = len(api_vals)
            api_mean = api_sum / n_api if n_api > 0 else 0.0
            api_var = sum((x - api_mean) ** 2 for x in api_vals) / n_api if n_api > 1 else 0.0
            api_std = math.sqrt(api_var) if n_api > 1 else 0.0
            
            if api_mean > 0.0 and api_std / api_mean < 0.20:
                profile = "Steady"
            elif api_mean > 0.0 and api_std / api_mean > 1.5:
                profile = "Bursty"
            else:
                profile = "Cyclic"

        # Calculate Optimization Potential dynamically using S3 Pricing Rates
        standard_rate = S3_STANDARD_GB_RATE
        ia_rate = S3_STANDARD_IA_GB_RATE
        glacier_rate = S3_GLACIER_GB_RATE

        if size_mean == 0.0:
            opt_potential = 0.0
        elif profile == "Inactive" or profile == "Low_Utility":
            # Can safely transition to standard Glacier
            opt_potential = (standard_rate - glacier_rate) / standard_rate  # (0.023 - 0.0036) / 0.023 = 0.8435
        elif api_sum < 100.0:
            # Low API access, safe transition to Infrequent Access (Standard-IA)
            opt_potential = (standard_rate - ia_rate) / standard_rate  # (0.023 - 0.0125) / 0.023 = 0.4565
        else:
            # High activity, must remain on Standard tier
            opt_potential = 0.0

        # Calculate Performance Risk (proportional to retrieval frequency)
        # Transitioning active buckets to Glacier creates retrieval latency and cost penalties
        perf_risk = min(1.0, api_sum / 500.0)  # High risk if there are more than 500 API calls

        return {
            "utilization_profile": profile,
            "optimization_potential": round(opt_potential, 4),
            "performance_risk": round(perf_risk, 4)
        }

# Register labeler
LabelRegistry.register("s3", S3Labeler)
