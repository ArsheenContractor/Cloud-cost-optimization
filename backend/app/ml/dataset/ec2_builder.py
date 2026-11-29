import math
from datetime import datetime, timezone
from typing import List, Dict, Any
from app.ml.dataset.base_builder import BaseDatasetBuilder
from app.ml.registry import DatasetRegistry
from app.models import CloudResource, ProcessedMetric, TelemetryMetric

class EC2DatasetBuilder(BaseDatasetBuilder):
    def get_service_type(self) -> str:
        return "ec2"

    def get_features_list(self) -> List[str]:
        return [
            "cpu_util_mean", "cpu_util_max", "cpu_util_min", "cpu_util_std", "cpu_util_var",
            "cpu_util_p95", "cpu_util_peak_to_avg", "cpu_util_cv",
            "net_total_mb_mean", "net_total_mb_max", "net_total_mb_sum",
            "mem_util_mean", "mem_util_max",
            "storage_util_mean", "storage_util_max",
            "cpu_trend_slope",
            "consecutive_idle_hours", "consecutive_high_hours",
            "weekday_cpu_mean", "weekend_cpu_mean",
            "business_hour_cpu_mean", "non_business_hour_cpu_mean",
            "day_cpu_mean", "night_cpu_mean",
            "active_hours_ratio", "idle_hours_ratio", "cpu_burst_frequency",
            "vcpu_count", "memory_size_gb", "architecture", "resource_age_days",
            "memory_is_missing", "memory_missing_reason",
            "storage_is_missing", "storage_missing_reason",
            "temporal_weekend_missing", "temporal_weekday_missing",
            "temporal_business_hour_missing", "temporal_day_missing"
        ]

    def _get_instance_hardware(self, instance_type: str) -> tuple:
        # Standard hardware specifications for mock instances
        hw_spec = {
            "t3.micro": (2, 1.0, "x86_64"),
            "t3.medium": (2, 4.0, "x86_64"),
            "m5.large": (2, 8.0, "x86_64"),
            "c6g.xlarge": (4, 8.0, "arm64"),
            "r5.2xlarge": (8, 64.0, "x86_64")
        }
        return hw_spec.get(instance_type.lower(), (2, 4.0, "x86_64"))

    def extract_window_features(self, resource: CloudResource, start_time: datetime, end_time: datetime) -> Dict[str, Any]:
        # 1. Fetch processed metrics in window
        metrics = self.db.query(ProcessedMetric).filter(
            ProcessedMetric.instance_id == resource.resource_id,
            ProcessedMetric.timestamp >= start_time,
            ProcessedMetric.timestamp <= end_time
        ).order_by(ProcessedMetric.timestamp.asc()).all()

        cpu_vals = [m.cpu_utilization for m in metrics if m.cpu_utilization is not None]
        net_vals = [m.network_total_mb for m in metrics if m.network_total_mb is not None]

        # 2. Fetch raw memory/storage metrics in window
        mem_metrics = self.db.query(TelemetryMetric).filter(
            TelemetryMetric.resource_id == resource.resource_id,
            TelemetryMetric.metric_name == "MemoryUtilization",
            TelemetryMetric.timestamp >= start_time,
            TelemetryMetric.timestamp <= end_time
        ).all()
        mem_vals = [m.metric_value for m in mem_metrics if m.metric_value is not None]

        storage_metrics = self.db.query(TelemetryMetric).filter(
            TelemetryMetric.resource_id == resource.resource_id,
            TelemetryMetric.metric_name == "StorageUtilization",
            TelemetryMetric.timestamp >= start_time,
            TelemetryMetric.timestamp <= end_time
        ).all()
        storage_vals = [m.metric_value for m in storage_metrics if m.metric_value is not None]

        # Check total database presence to determine missing reasons
        total_mem_count = self.db.query(TelemetryMetric).filter(
            TelemetryMetric.resource_id == resource.resource_id,
            TelemetryMetric.metric_name == "MemoryUtilization"
        ).count()

        total_storage_count = self.db.query(TelemetryMetric).filter(
            TelemetryMetric.resource_id == resource.resource_id,
            TelemetryMetric.metric_name == "StorageUtilization"
        ).count()

        # Calculate CPU Stats
        n_cpu = len(cpu_vals)
        cpu_mean = sum(cpu_vals) / n_cpu if n_cpu > 0 else None
        cpu_max = max(cpu_vals) if n_cpu > 0 else None
        cpu_min = min(cpu_vals) if n_cpu > 0 else None
        
        cpu_var = sum((x - cpu_mean) ** 2 for x in cpu_vals) / n_cpu if n_cpu > 1 else 0.0
        cpu_std = math.sqrt(cpu_var) if n_cpu > 1 else 0.0
        
        cpu_p95 = sorted(cpu_vals)[int(0.95 * n_cpu)] if n_cpu > 0 else None
        cpu_peak_to_avg = cpu_max / cpu_mean if cpu_mean and cpu_mean > 0 else None
        cpu_cv = cpu_std / cpu_mean if cpu_mean and cpu_mean > 0 else None

        # Calculate Network Stats
        n_net = len(net_vals)
        net_mean = sum(net_vals) / n_net if n_net > 0 else None
        net_max = max(net_vals) if n_net > 0 else None
        net_sum = sum(net_vals) if n_net > 0 else None

        # Calculate Memory Stats & Missingness Policy
        if not mem_vals:
            mem_mean = None
            mem_max = None
            memory_is_missing = True
            memory_missing_reason = "NOT_COLLECTED" if total_mem_count == 0 else "COLLECTION_FAILURE"
        else:
            mem_mean = sum(mem_vals) / len(mem_vals)
            mem_max = max(mem_vals)
            memory_is_missing = False
            memory_missing_reason = "NA"

        # Calculate Storage Stats & Missingness Policy
        if not storage_vals:
            storage_mean = None
            storage_max = None
            storage_is_missing = True
            storage_missing_reason = "NOT_COLLECTED" if total_storage_count == 0 else "COLLECTION_FAILURE"
        else:
            storage_mean = sum(storage_vals) / len(storage_vals)
            storage_max = max(storage_vals)
            storage_is_missing = False
            storage_missing_reason = "NA"

        # Linear Trend Slope (24h/7d/14d dynamic)
        if n_cpu >= 2:
            x_mean = (n_cpu - 1) / 2.0
            num = sum((i - x_mean) * (cpu_vals[i] - cpu_mean) for i in range(n_cpu))
            den = sum((i - x_mean) ** 2 for i in range(n_cpu))
            cpu_trend_slope = num / den if den != 0 else 0.0
        else:
            cpu_trend_slope = 0.0

        # Consecutive hours thresholds
        consecutive_idle_hours = 0
        consecutive_high_hours = 0
        
        curr_idle = 0
        curr_high = 0
        for m in metrics:
            if m.cpu_utilization is not None:
                # Idle: CPU < 5%
                if m.cpu_utilization < 5.0:
                    curr_idle += 1
                    consecutive_idle_hours = max(consecutive_idle_hours, curr_idle)
                else:
                    curr_idle = 0
                
                # High: CPU > 80%
                if m.cpu_utilization > 80.0:
                    curr_high += 1
                    consecutive_high_hours = max(consecutive_high_hours, curr_high)
                else:
                    curr_high = 0

        # Temporal Partitioning
        weekday_cpus = []
        weekend_cpus = []
        biz_cpus = []
        non_biz_cpus = []
        day_cpus = []
        night_cpus = []

        for m in metrics:
            if m.cpu_utilization is not None:
                ts = m.timestamp
                if ts.tzinfo is None:
                    ts = ts.replace(tzinfo=timezone.utc)
                
                # Weekday vs Weekend
                if ts.weekday() < 5:
                    weekday_cpus.append(m.cpu_utilization)
                else:
                    weekend_cpus.append(m.cpu_utilization)
                
                # Business Hours (09:00 - 17:00)
                if ts.hour >= 9 and ts.hour < 17:
                    biz_cpus.append(m.cpu_utilization)
                else:
                    non_biz_cpus.append(m.cpu_utilization)
                
                # Day vs Night (06:00 - 18:00)
                if ts.hour >= 6 and ts.hour < 18:
                    day_cpus.append(m.cpu_utilization)
                else:
                    night_cpus.append(m.cpu_utilization)

        # Behavioral Features
        active_hours = sum(1 for x in cpu_vals if x > 1.0)
        active_hours_ratio = active_hours / n_cpu if n_cpu > 0 else None
        
        idle_hours = sum(1 for x in cpu_vals if x < 5.0)
        idle_hours_ratio = idle_hours / n_cpu if n_cpu > 0 else None
        
        cpu_burst_frequency = sum(1 for x in cpu_vals if x > 50.0)

        # Hardware Config Specifications
        instance_type = "unknown"
        if resource.service_metadata and "instance_type" in resource.service_metadata:
            instance_type = resource.service_metadata["instance_type"]
            
        vcpu_count, memory_size_gb, architecture = self._get_instance_hardware(instance_type)

        launch_time = resource.launch_time or datetime.now(timezone.utc)
        if launch_time.tzinfo is None:
            launch_time = launch_time.replace(tzinfo=timezone.utc)
        resource_age_days = max(0.0, (end_time - launch_time).total_seconds() / 86400.0)

        return {
            "cpu_util_mean": cpu_mean,
            "cpu_util_max": cpu_max,
            "cpu_util_min": cpu_min,
            "cpu_util_std": cpu_std,
            "cpu_util_var": cpu_var,
            "cpu_util_p95": cpu_p95,
            "cpu_util_peak_to_avg": cpu_peak_to_avg,
            "cpu_util_cv": cpu_cv,
            "net_total_mb_mean": net_mean,
            "net_total_mb_max": net_max,
            "net_total_mb_sum": net_sum,
            "mem_util_mean": mem_mean,
            "mem_util_max": mem_max,
            "storage_util_mean": storage_mean,
            "storage_util_max": storage_max,
            "cpu_trend_slope": cpu_trend_slope,
            "consecutive_idle_hours": consecutive_idle_hours,
            "consecutive_high_hours": consecutive_high_hours,
            "weekday_cpu_mean": sum(weekday_cpus) / len(weekday_cpus) if weekday_cpus else None,
            "weekend_cpu_mean": sum(weekend_cpus) / len(weekend_cpus) if weekend_cpus else None,
            "business_hour_cpu_mean": sum(biz_cpus) / len(biz_cpus) if biz_cpus else None,
            "non_business_hour_cpu_mean": sum(non_biz_cpus) / len(non_biz_cpus) if non_biz_cpus else None,
            "day_cpu_mean": sum(day_cpus) / len(day_cpus) if day_cpus else None,
            "night_cpu_mean": sum(night_cpus) / len(night_cpus) if night_cpus else None,
            "active_hours_ratio": active_hours_ratio,
            "idle_hours_ratio": idle_hours_ratio,
            "cpu_burst_frequency": cpu_burst_frequency,
            "vcpu_count": vcpu_count,
            "memory_size_gb": memory_size_gb,
            "architecture": architecture,
            "resource_age_days": round(resource_age_days, 2),
            "memory_is_missing": memory_is_missing,
            "memory_missing_reason": memory_missing_reason,
            "storage_is_missing": storage_is_missing,
            "storage_missing_reason": storage_missing_reason,
            "temporal_weekend_missing": not bool(weekend_cpus),
            "temporal_weekday_missing": not bool(weekday_cpus),
            "temporal_business_hour_missing": not bool(biz_cpus),
            "temporal_day_missing": not bool(day_cpus)
        }

# Register the builder
DatasetRegistry.register("ec2", EC2DatasetBuilder)
