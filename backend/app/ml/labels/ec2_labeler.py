import math
from datetime import datetime, timezone
from typing import List, Dict, Any
from app.ml.labels.base_labeler import BaseLabeler
from app.ml.labels.registry import LabelRegistry
from app.models import CloudResource, ProcessedMetric, TelemetryMetric

class EC2Labeler(BaseLabeler):
    def get_service_type(self) -> str:
        return "ec2"

    def get_approved_profiles(self) -> List[str]:
        return ["Inactive", "Low_Utility", "Steady", "Bursty", "Cyclic"]

    def _get_specs(self) -> Dict[str, Dict[str, Any]]:
        return {
            "t3.micro": {"cpu": 2, "mem": 1.0, "price": 0.0104, "family": "t3"},
            "t3.medium": {"cpu": 2, "mem": 4.0, "price": 0.0416, "family": "t3"},
            "m5.large": {"cpu": 2, "mem": 8.0, "price": 0.0960, "family": "m5"},
            "c6g.xlarge": {"cpu": 4, "mem": 8.0, "price": 0.1360, "family": "c6g"},
            "r5.2xlarge": {"cpu": 8, "mem": 64.0, "price": 0.5040, "family": "r5"}
        }

    def calculate_labels(self, resource: CloudResource, start_t: datetime, end_t: datetime) -> Dict[str, Any]:
        # 1. Fetch future processed metrics
        metrics = self.db.query(ProcessedMetric).filter(
            ProcessedMetric.instance_id == resource.resource_id,
            ProcessedMetric.timestamp >= start_t,
            ProcessedMetric.timestamp <= end_t
        ).order_by(ProcessedMetric.timestamp.asc()).all()

        cpu_vals = [m.cpu_utilization for m in metrics if m.cpu_utilization is not None]
        net_vals = [m.network_total_mb for m in metrics if m.network_total_mb is not None]

        # 2. Fetch raw memory/storage metrics
        mem_metrics = self.db.query(TelemetryMetric).filter(
            TelemetryMetric.resource_id == resource.resource_id,
            TelemetryMetric.metric_name == "MemoryUtilization",
            TelemetryMetric.timestamp >= start_t,
            TelemetryMetric.timestamp <= end_t
        ).all()
        mem_vals = [m.metric_value for m in mem_metrics if m.metric_value is not None]

        storage_metrics = self.db.query(TelemetryMetric).filter(
            TelemetryMetric.resource_id == resource.resource_id,
            TelemetryMetric.metric_name == "StorageUtilization",
            TelemetryMetric.timestamp >= start_t,
            TelemetryMetric.timestamp <= end_t
        ).all()
        storage_vals = [m.metric_value for m in storage_metrics if m.metric_value is not None]

        n_cpu = len(cpu_vals)
        cpu_max = max(cpu_vals) if n_cpu > 0 else 0.0
        cpu_mean = sum(cpu_vals) / n_cpu if n_cpu > 0 else 0.0
        net_sum = sum(net_vals) if net_vals else 0.0

        cpu_var = sum((x - cpu_mean) ** 2 for x in cpu_vals) / n_cpu if n_cpu > 1 else 0.0
        cpu_std = math.sqrt(cpu_var) if n_cpu > 1 else 0.0

        # Telemetry missingness guard: if memory telemetry is missing, return None to exclude
        if len(mem_vals) == 0:
            return None

        # Calculate Utilization Profile
        if cpu_max < 5.0 and net_sum < 1.0:
            profile = "Inactive"
        elif cpu_max < 20.0 and cpu_mean < 5.0:
            profile = "Low_Utility"
        elif cpu_mean > 20.0 and cpu_std < 10.0:
            profile = "Steady"
        else:
            # Check spikiness
            peak_to_avg = cpu_max / cpu_mean if cpu_mean > 0 else 0.0
            if peak_to_avg > 5.0 and cpu_max > 50.0:
                profile = "Bursty"
            else:
                # Cyclic / Default
                profile = "Cyclic"

        # Calculate Optimization Potential
        # Resolve target specs dynamically based on future footprint
        cpu_p95 = sorted(cpu_vals)[int(0.95 * n_cpu)] if n_cpu > 0 else 0.0
        mem_p95 = sorted(mem_vals)[int(0.95 * len(mem_vals))] if mem_vals else 0.0

        # Current Specs
        instance_type = (resource.service_metadata or {}).get("instance_type", "m5.large").lower()
        specs = self._get_specs()
        curr_spec = specs.get(instance_type, specs["m5.large"])
        
        # Calculate target requirements with safety headroom
        target_cpu_percentage = max(cpu_p95 * 1.50, 10.0)  # Safe CPU ceiling
        target_cores = (target_cpu_percentage / 100.0) * curr_spec["cpu"]
        target_mem_gb = max((mem_p95 / 100.0) * curr_spec["mem"] * 1.25, 0.5) if mem_p95 > 0 else 0.5

        # Find the lowest safe optimization target
        cheapest_safe_price = curr_spec["price"]
        
        for name, spec in specs.items():
            # Must satisfy CPU cores and Memory GB
            if spec["cpu"] >= target_cores and spec["mem"] >= target_mem_gb:
                # Must be cheaper than or equal to current price
                if spec["price"] < cheapest_safe_price:
                    cheapest_safe_price = spec["price"]

        opt_potential = (curr_spec["price"] - cheapest_safe_price) / curr_spec["price"]

        # Calculate Performance Risk (Weakest-Link Bottleneck Strategy)
        r_cpu = sum(1 for x in cpu_vals if x > 85.0) / n_cpu if n_cpu > 0 else 0.0
        r_mem = sum(1 for x in mem_vals if x > 90.0) / len(mem_vals) if mem_vals else 0.0
        r_net = sum(1 for x in net_vals if x > 200.0) / len(net_vals) if net_vals else 0.0  # Assumes 200MB/hour is close to max throughput
        r_storage = sum(1 for x in storage_vals if x > 90.0) / len(storage_vals) if storage_vals else 0.0

        perf_risk = max(r_cpu, r_mem, r_net, r_storage)

        return {
            "utilization_profile": profile,
            "optimization_potential": round(opt_potential, 4),
            "performance_risk": round(perf_risk, 4)
        }

# Register labeler
LabelRegistry.register("ec2", EC2Labeler)
