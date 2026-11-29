import random
import math
from datetime import datetime, timedelta, timezone
from typing import Dict, Any, List
from sqlalchemy.orm import Session

from app.models import CloudResource, TelemetryMetric, ProcessedMetric, OptimizationCandidate, OptimizationDecision, PolicyEvaluation, AutomationAuditLog, RecommendationFeedback
from app.preprocessing.data_processor import preprocess_raw_telemetry
from app.ml.labels import LabelRegistry
from app.ml.config import LabelConfig

def generate_synthetic_scenarios(
    db: Session,
    num_resources_per_class: int = 6,
    hours: int = 72,
    reset_existing: bool = True
) -> Dict[str, Any]:
    """
    Generates synthetic cloud resources and realistic, stochastic telemetry metrics covering all
    approved profiles and performance risk conditions across EC2, S3, and Lambda.
    
    Data incorporates realistic time-series autocorrelation (AR1 noise), boundary jitter,
    and stochastic transitions so models learn true predictive patterns with realistic metrics.
    """
    print("=== Generating Stochastic Synthetic Workload Scenarios ===")
    random.seed(42)
    import numpy as np
    np.random.seed(42)

    if reset_existing:
        print("Resetting existing synthetic resources and telemetry...")
        synth_resources = db.query(CloudResource).filter(
            CloudResource.resource_id.like("synth-%")
        ).all()
        synth_ids = [r.resource_id for r in synth_resources]
        
        if synth_ids:
            # Purge dependent optimization decisions, candidates, policy evaluations, audit logs, and feedback first
            decision_ids = [d.id for d in db.query(OptimizationDecision).filter(OptimizationDecision.instance_id.in_(synth_ids)).all()]
            if decision_ids:
                db.query(RecommendationFeedback).filter(RecommendationFeedback.decision_id.in_(decision_ids)).delete(synchronize_session=False)
                db.query(PolicyEvaluation).filter(PolicyEvaluation.decision_id.in_(decision_ids)).delete(synchronize_session=False)
            
            db.query(OptimizationDecision).filter(OptimizationDecision.instance_id.in_(synth_ids)).delete(synchronize_session=False)
            db.query(OptimizationCandidate).filter(OptimizationCandidate.instance_id.in_(synth_ids)).delete(synchronize_session=False)
            db.query(AutomationAuditLog).filter(AutomationAuditLog.instance_id.in_(synth_ids)).delete(synchronize_session=False)
            
            db.query(ProcessedMetric).filter(ProcessedMetric.instance_id.in_(synth_ids)).delete(synchronize_session=False)
            db.query(TelemetryMetric).filter(TelemetryMetric.resource_id.in_(synth_ids)).delete(synchronize_session=False)
            db.query(CloudResource).filter(CloudResource.resource_id.in_(synth_ids)).delete(synchronize_session=False)
            db.commit()
            print(f"[OK] Purged {len(synth_ids)} existing synthetic resources.")

    base_time = datetime(2026, 7, 19, 0, 0, 0, tzinfo=timezone.utc)
    start_time = base_time - timedelta(hours=hours)

    label_config = LabelConfig()
    services = ["ec2", "s3", "lambda"]
    
    total_resources = 0
    total_telemetry = 0

    for service in services:
        labeler_cls = LabelRegistry.get_labeler(service)
        if not labeler_cls:
            continue
            
        labeler = labeler_cls(db, label_config)
        approved_profiles = labeler.get_approved_profiles()
        print(f"\nService '{service.upper()}': approved profiles = {approved_profiles}")

        for profile in approved_profiles:
            for idx in range(1, num_resources_per_class + 1):
                res_id = f"synth-{service}-{profile.lower()}-{idx:02d}"
                
                tags = {
                    "is_synthetic": True,
                    "resource_source": "synthetic",
                    "Environment": "Synthetic-Test",
                    "ProfileTarget": profile
                }
                
                service_metadata = {
                    "is_synthetic": True,
                    "resource_source": "synthetic"
                }

                if service == "ec2":
                    instance_types = ["t3.micro", "t3.medium", "m5.large", "c6g.xlarge", "r5.2xlarge"]
                    inst_type = instance_types[(idx - 1) % len(instance_types)]
                    service_metadata["instance_type"] = inst_type
                    res_type = "ec2"
                elif service == "s3":
                    res_type = "s3"
                else:
                    runtimes = ["python3.11", "nodejs18.x"]
                    service_metadata["runtime"] = runtimes[(idx - 1) % len(runtimes)]
                    service_metadata["memory_size"] = 128 if idx % 2 == 1 else 256
                    service_metadata["timeout"] = 3.0
                    res_type = "lambda"

                # Upsert CloudResource
                resource = db.query(CloudResource).filter(CloudResource.resource_id == res_id).first()
                regions = ["us-east-1", "us-west-2", "ap-southeast-2"]
                rotated_region = regions[idx % len(regions)]

                if not resource:
                    resource = CloudResource(
                        resource_id=res_id,
                        resource_type=res_type,
                        resource_name=f"Synthetic {service.upper()} {profile} {idx}",
                        state="running" if service == "ec2" else "active",
                        region=rotated_region,
                        launch_time=start_time - timedelta(days=30),
                        tags=tags,
                        service_metadata=service_metadata
                    )
                    db.add(resource)
                else:
                    resource.region = rotated_region
                    resource.tags = tags
                    resource.service_metadata = service_metadata
                db.commit()
                total_resources += 1

                # Generate stochastic telemetry per hour
                is_boundary_resource = (idx >= num_resources_per_class - 1)
                ar1_state = 0.0

                for h in range(hours):
                    ts = start_time + timedelta(hours=h)
                    hour_of_day = ts.hour
                    
                    ar1_state = 0.65 * ar1_state + random.gauss(0, 0.5)

                    if service == "ec2":
                        metrics_dict = _generate_ec2_stochastic(profile, hour_of_day, h, is_boundary_resource, ar1_state)
                    elif service == "s3":
                        metrics_dict = _generate_s3_stochastic(profile, hour_of_day, h, is_boundary_resource, ar1_state)
                    else:
                        metrics_dict = _generate_lambda_stochastic(profile, hour_of_day, h, is_boundary_resource, ar1_state)

                    for metric_name, val in metrics_dict.items():
                        m = TelemetryMetric(
                            resource_id=res_id,
                            resource_type=res_type,
                            metric_name=metric_name,
                            metric_value=round(float(val), 4),
                            timestamp=ts
                        )
                        db.add(m)
                        total_telemetry += 1

                db.commit()

    print(f"\n[OK] Successfully created {total_resources} synthetic resources and {total_telemetry} raw telemetry records.")

    # Run data processor preprocessing into ProcessedMetric
    print("Running telemetry preprocessing pipeline (TelemetryMetric -> ProcessedMetric)...")
    proc_res = preprocess_raw_telemetry(db, hours=24000)
    print(f"[OK] Preprocessing completed: {proc_res['total_processed']} metrics preprocessed.")

    return {
        "status": "success",
        "total_resources": total_resources,
        "total_telemetry": total_telemetry,
        "processed_metrics": proc_res["total_processed"]
    }


def _generate_ec2_stochastic(profile: str, hour_of_day: int, h: int, is_boundary: bool, noise: float) -> Dict[str, float]:
    """Generates stochastic EC2 telemetry matching profile rules."""
    if profile == "Inactive":
        cpu = max(0.2, min(4.2, 1.8 + noise * 0.3))
        net_in = 0.0
        net_out = 0.0
        mem = max(5.0, min(25.0, 10.0 + noise * 1.0))
        storage = 15.0 + noise * 0.2

    elif profile == "Low_Utility":
        cpu = max(1.2, min(14.0, 3.8 + 2.5 * (1.0 if h % 12 == 0 else 0.0) + noise * 0.4))
        net_in = max(100.0, 1500.0 + noise * 200.0)
        net_out = max(100.0, 1200.0 + noise * 150.0)
        mem = max(10.0, min(45.0, 20.0 + noise * 1.5))
        storage = 20.0 + noise * 0.5

    elif profile == "Steady":
        # Mean > 20.0, std < 10.0
        cpu = max(22.0, min(42.0, 32.0 + noise * 1.8))
        net_in = max(5000.0, 50000.0 + noise * 3000.0)
        net_out = max(5000.0, 40000.0 + noise * 2500.0)
        mem = max(20.0, min(65.0, 42.0 + noise * 2.0))
        storage = 35.0 + noise * 1.0

    elif profile == "Bursty":
        # peak_to_avg > 5.0 and cpu_max > 50.0
        if h % 12 == 0:
            cpu = max(75.0, min(95.0, 88.0 + noise * 2.0))
            net_in = max(20000.0, 120000.0 + noise * 10000.0)
            net_out = max(20000.0, 100000.0 + noise * 8000.0)
        else:
            cpu = max(1.0, min(5.5, 3.0 + noise * 0.4))
            net_in = max(200.0, 2000.0 + noise * 300.0)
            net_out = max(200.0, 1500.0 + noise * 200.0)
        mem = max(15.0, min(80.0, 30.0 + noise * 2.0))
        storage = 25.0 + noise * 1.0

    else:  # Cyclic
        diurnal = math.sin((hour_of_day - 8) * math.pi / 12.0)
        cpu = max(12.0, min(78.0, 40.0 + 28.0 * diurnal + noise * 2.5))
        net_in = max(3000.0, 60000.0 + 35000.0 * diurnal + noise * 4000.0)
        net_out = max(2000.0, 45000.0 + 25000.0 * diurnal + noise * 3000.0)
        mem = max(20.0, min(75.0, 48.0 + 15.0 * diurnal + noise * 2.0))
        storage = 40.0 + noise * 1.5

    # Boundary performance risk spikes
    if is_boundary and (h % 10 == 0):
        cpu = max(88.0, cpu)
        mem = max(93.0, mem)

    return {
        "CPUUtilization": cpu,
        "NetworkIn": net_in,
        "NetworkOut": net_out,
        "MemoryUtilization": mem,
        "StorageUtilization": storage
    }


def _generate_s3_stochastic(profile: str, hour_of_day: int, h: int, is_boundary: bool, noise: float) -> Dict[str, float]:
    """Generates stochastic S3 telemetry matching profile rules."""
    if profile == "Inactive":
        objects = 0.0
        size_bytes = 0.0
        api_requests = 0.0
    elif profile == "Low_Utility":
        if h % 10 < 3:  # 30% empty periods
            objects = 0.0
            size_bytes = 0.0
        else:
            objects = max(10.0, 800.0 + noise * 50.0)
            size_bytes = max(1000.0, 50.0 * 1024.0 * 1024.0 + noise * 500000.0)
        api_requests = 0.0
    elif profile == "Steady":
        objects = max(500.0, 25000.0 + noise * 1000.0)
        size_bytes = max(100000.0, 8.0 * 1024.0 * 1024.0 * 1024.0 + noise * 50000000.0)
        api_requests = max(10.0, 45.0 + noise * 1.5)
    elif profile == "Bursty":
        objects = max(100.0, 15000.0 + noise * 800.0)
        size_bytes = max(50000.0, 4.0 * 1024.0 * 1024.0 * 1024.0 + noise * 30000000.0)
        if h % 12 == 0:
            api_requests = max(200.0, 450.0 + noise * 15.0)
        else:
            api_requests = max(0.0, 2.0 + noise * 0.5)
    else:  # Cyclic
        objects = max(1000.0, 40000.0 + noise * 1500.0)
        size_bytes = max(1000000.0, 12.0 * 1024.0 * 1024.0 * 1024.0 + noise * 100000000.0)
        diurnal = math.sin((hour_of_day - 8) * math.pi / 12.0)
        api_requests = max(2.0, 55.0 + 35.0 * diurnal + noise * 3.0)

    if is_boundary and (h % 8 == 0):
        api_requests = max(api_requests, 120.0 + noise * 5.0)

    return {
        "NumberOfObjects": objects,
        "BucketSizeBytes": size_bytes,
        "APIRequests": api_requests
    }


def _generate_lambda_stochastic(profile: str, hour_of_day: int, h: int, is_boundary: bool, noise: float) -> Dict[str, float]:
    """Generates stochastic Lambda telemetry matching profile rules."""
    if profile == "Inactive":
        invocations = 0.0
        duration = 0.0
        errors = 0.0
        memory_util = 0.0
    elif profile == "Low_Utility":
        invocations = max(0.0, 2.0 + noise * 0.4)
        duration = max(10.0, 40.0 + noise * 3.0)
        errors = 0.0
        memory_util = max(5.0, 20.0 + noise * 1.5)
    elif profile == "Steady":
        invocations = max(20.0, 90.0 + noise * 2.0)
        duration = max(20.0, 110.0 + noise * 5.0)
        errors = 0.0
        memory_util = max(10.0, 40.0 + noise * 2.0)
    elif profile == "Bursty":
        if h % 12 == 0:
            invocations = max(200.0, 550.0 + noise * 20.0)
            duration = max(100.0, 320.0 + noise * 15.0)
        else:
            invocations = max(0.0, 2.0 + noise * 0.4)
            duration = max(10.0, 35.0 + noise * 3.0)
        errors = 0.0
        memory_util = max(10.0, 35.0 + noise * 2.0)
    else:  # Cyclic
        diurnal = math.sin((hour_of_day - 8) * math.pi / 12.0)
        invocations = max(2.0, 75.0 + 55.0 * diurnal + noise * 4.0)
        duration = max(15.0, 140.0 + 50.0 * diurnal + noise * 8.0)
        errors = 0.0
        memory_util = max(15.0, 48.0 + 12.0 * diurnal + noise * 3.0)

    if is_boundary and (h % 6 == 0):
        memory_util = max(92.0, memory_util)
        errors = max(3.0, errors + 2.0)

    return {
        "Invocations": invocations,
        "Duration": duration,
        "Errors": errors,
        "MemoryUtilization": memory_util
    }
