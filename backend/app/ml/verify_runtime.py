import os
import shutil
import json
import pandas as pd
from datetime import datetime, timezone, timedelta
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.database import Base
from app.models import CloudResource, OptimizationCandidate, ProcessedMetric, TelemetryMetric
from app.ml.config import TrainingConfig
from app.ml.training.trainer import ModelTrainer
from app.assessment.assessment_engine import AssessmentEngine, ModelCache
from app.decision.legacy_strategies import (
    EC2RecommendationStrategy, S3RecommendationStrategy, LambdaRecommendationStrategy
)

def run_runtime_verification():
    print("=== Sprint 8B.9: Runtime ML Integration Verification ===")
    
    # 1. Setup folders
    temp_dir = "./verification_run_temp"
    models_dir = "./verification_run_models"
    eval_reports_dir = "./verification_run_eval_reports"
    
    for d in [temp_dir, models_dir, eval_reports_dir]:
        if os.path.exists(d):
            shutil.rmtree(d, ignore_errors=True)
        os.makedirs(d, exist_ok=True)

    # 2. Setup SQLite database session
    db_path = os.path.join(temp_dir, "test_runtime.db")
    engine = create_engine(f"sqlite:///{db_path}")
    SessionLocal = sessionmaker(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()

    try:
        now = datetime.now(timezone.utc)

        # 3. Create mock database resources and telemetry for all three services
        services_data = {
            "ec2": {
                "features": ["cpu_util_mean", "cpu_util_max", "architecture"],
                "resource": CloudResource(
                    resource_id="res-ec2-0",
                    resource_type="ec2",
                    state="running",
                    region="us-east-1",
                    service_metadata={"instance_type": "t3.micro"},
                    tags={"Environment": "production", "Criticality": "High"}
                ),
                "candidate": OptimizationCandidate(
                    instance_id="res-ec2-0",
                    rule_name="Idle Resource",
                    severity="High",
                    finding_reason="Idle cpu",
                    is_active=True,
                    metrics_summary={"avg_cpu": 2.5, "peak_cpu": 4.0, "network_total_mb": 150.0}
                ),
                "strategy_class": EC2RecommendationStrategy
            },
            "s3": {
                "features": ["bucket_size_mb_mean", "objects_count_mean", "region"],
                "resource": CloudResource(
                    resource_id="res-s3-0",
                    resource_type="s3",
                    state="active",
                    region="us-east-1",
                    service_metadata={},
                    tags={"Environment": "production", "Criticality": "High"}
                ),
                "candidate": OptimizationCandidate(
                    instance_id="res-s3-0",
                    rule_name="Empty Bucket",
                    severity="Medium",
                    finding_reason="No objects stored",
                    is_active=True,
                    metrics_summary={"total_size_mb": 0.0, "max_objects": 0.0, "access_pattern": "Inactive"}
                ),
                "strategy_class": S3RecommendationStrategy
            },
            "lambda": {
                "features": ["invocations_sum", "duration_ms_mean", "peak_mem_util"],
                "resource": CloudResource(
                    resource_id="res-lambda-0",
                    resource_type="lambda",
                    state="active",
                    region="us-east-1",
                    service_metadata={"memory_size": 256},
                    tags={"Environment": "production", "Criticality": "High"}
                ),
                "candidate": OptimizationCandidate(
                    instance_id="res-lambda-0",
                    rule_name="Unused Function",
                    severity="High",
                    finding_reason="No invocations found",
                    is_active=True,
                    metrics_summary={"total_invocations": 0.0, "avg_duration_ms": 0.0, "error_rate": 0.0}
                ),
                "strategy_class": LambdaRecommendationStrategy
            }
        }

        # Add resources & candidates to DB
        for s_type, info in services_data.items():
            db.add(info["resource"])
            db.add(info["candidate"])
        db.commit()

        # Add processed metric telemetry & specific raw metrics to DB
        print("\n1. Seeding database telemetry for all three services...")
        for i in range(12):
            ts = now - timedelta(hours=i)
            # EC2 telemetry
            db.add(ProcessedMetric(
                instance_id="res-ec2-0",
                cpu_utilization=2.5,
                cpu_normalized=0.025,
                rolling_average_cpu=2.5,
                network_total_mb=12.5,
                cpu_load_category="Low",
                is_idle=False,
                timestamp=ts
            ))

            # S3 telemetry
            db.add(ProcessedMetric(
                instance_id="res-s3-0",
                cpu_utilization=0.0,  # Object count
                cpu_normalized=0.0,
                rolling_average_cpu=0.0,
                network_total_mb=0.0,  # size MB
                cpu_load_category="Low",
                is_idle=True,
                timestamp=ts
            ))
            db.add(TelemetryMetric(
                resource_id="res-s3-0",
                resource_type="s3",
                metric_name="APIRequests",
                metric_value=0.0,
                timestamp=ts
            ))

            # Lambda telemetry
            db.add(ProcessedMetric(
                instance_id="res-lambda-0",
                cpu_utilization=0.0,  # Invocations
                cpu_normalized=0.0,
                rolling_average_cpu=0.0,
                network_total_mb=0.0,  # Duration
                cpu_load_category="Low",
                is_idle=True,
                timestamp=ts
            ))
            db.add(TelemetryMetric(
                resource_id="res-lambda-0",
                resource_type="lambda",
                metric_name="MemoryUtilization",
                metric_value=15.0,
                timestamp=ts
            ))
            db.add(TelemetryMetric(
                resource_id="res-lambda-0",
                resource_type="lambda",
                metric_name="Errors",
                metric_value=0.0,
                timestamp=ts
            ))
        db.commit()

        # 4. Train temporary models for EC2, S3, Lambda
        print("\n2. Training Temporary Models using ModelTrainer...")
        train_config = TrainingConfig(
            max_depth=3,
            learning_rate=0.1,
            n_estimators=5,
            model_version="1.0.0",
            output_location=models_dir
        )

        for s_type, info in services_data.items():
            print(f"  Training models for {s_type.upper()}...")
            # Write temporary datasets
            for split in ["train", "val", "test"]:
                feat_rows = []
                for i in range(10):
                    row_data = {
                        "resource_id": f"res-{s_type}-0",
                        "window_end_time": "2026-07-15T00:00:00+00:00"
                    }
                    for f in info["features"]:
                        if f == "architecture":
                            row_data[f] = "x86_64"
                        elif f == "region":
                            row_data[f] = "us-east-1"
                        else:
                            row_data[f] = 2.5
                    feat_rows.append(row_data)

                lbl_rows = []
                utilization_profiles = ["Inactive", "Low_Utility", "Steady", "Bursty", "Cyclic"]
                for i in range(10):
                    lbl_rows.append({
                        "resource_id": f"res-{s_type}-0",
                        "window_end_time": "2026-07-15T00:00:00+00:00",
                        "utilization_profile": utilization_profiles[i % 5],
                        "optimization_potential": 0.90,
                        "performance_risk": 0.05
                    })

                pd.DataFrame(feat_rows).to_csv(os.path.join(temp_dir, f"dataset_{s_type}_{split}.csv"), index=False)
                pd.DataFrame(lbl_rows).to_csv(os.path.join(temp_dir, f"labels_{s_type}_{split}.csv"), index=False)

            trainer = ModelTrainer(s_type, info["features"], train_config)
            trainer.run_training(
                os.path.join(temp_dir, f"dataset_{s_type}_train.csv"), os.path.join(temp_dir, f"labels_{s_type}_train.csv"),
                os.path.join(temp_dir, f"dataset_{s_type}_val.csv"), os.path.join(temp_dir, f"labels_{s_type}_val.csv"),
                os.path.join(temp_dir, f"dataset_{s_type}_test.csv"), os.path.join(temp_dir, f"labels_{s_type}_test.csv")
            )

        # 5. E2E Data Flow Test for all three services
        print("\n3. Verifying live E2E Assessment Engine inference flow for all services...")
        ModelCache._cache.clear()
        ModelCache._load_count = 0

        for s_type, info in services_data.items():
            print(f"  Assessing {s_type.upper()}...")
            assessment = AssessmentEngine.assess_resource(
                db=db,
                resource=info["resource"],
                candidate=info["candidate"],
                model_version="1.0.0",
                models_dir=models_dir,
                evaluation_reports_dir=eval_reports_dir
            )

            if not assessment.ml_applied:
                print(f"DEBUG: {s_type} assessment failed fallback_reason: {assessment.fallback_reason}")
                print(f"DEBUG: {s_type} assessment failed telemetry_used_str: {assessment.telemetry_used_str}")
            assert assessment.ml_applied is True
            assert assessment.utilization_profile in ["Inactive", "Low_Utility", "Steady", "Bursty", "Cyclic"]
            assert 0.0 <= assessment.performance_risk_score <= 1.0
            assert 0.0 <= assessment.optimization_potential_score <= 1.0
            assert assessment.confidence > 0.0
            assert assessment.model_provenance is not None
            assert assessment.probabilities is not None
            assert assessment.explainability_ref is not None
            print(f"    [OK] E2E prediction verified successfully.")

        # 6. Repeated Inference Caching Verification
        print("\n4. Verifying ModelCache lazy-load and cache reuse...")
        ModelCache._cache.clear()
        ModelCache._load_count = 0

        # Load S3 models on first request (disk loads increment by 3)
        AssessmentEngine.assess_resource(
            db=db,
            resource=services_data["s3"]["resource"],
            candidate=services_data["s3"]["candidate"],
            model_version="1.0.0",
            models_dir=models_dir,
            evaluation_reports_dir=eval_reports_dir
        )
        assert ModelCache._load_count == 3

        # Second request must reuse cached objects (disk loads must not increment)
        AssessmentEngine.assess_resource(
            db=db,
            resource=services_data["s3"]["resource"],
            candidate=services_data["s3"]["candidate"],
            model_version="1.0.0",
            models_dir=models_dir,
            evaluation_reports_dir=eval_reports_dir
        )
        assert ModelCache._load_count == 3
        print("  [OK] Lazy loading and cache reuse verified.")

        # 7. Graceful Degradation & Fallback Reason Test
        print("\n5. Verifying Graceful Degradation upon missing model binaries...")
        assessment_fallback = AssessmentEngine.assess_resource(
            db=db,
            resource=services_data["ec2"]["resource"],
            candidate=services_data["ec2"]["candidate"],
            model_version="2.0.0",  # Non-existent version
            models_dir=models_dir,
            evaluation_reports_dir=eval_reports_dir
        )
        
        assert assessment_fallback.ml_applied is False
        assert assessment_fallback.fallback_reason is not None
        assert "not found" in assessment_fallback.fallback_reason
        assert assessment_fallback.utilization_profile == "Inactive"  # Rule-based fallback profile
        assert assessment_fallback.optimization_potential_score == 0.95  # Rule-based candidate score
        print("  [OK] Fallback execution succeeded with fallback reason recorded.")

        # 8. Decision Engine Integration Test
        print("\n6. Verifying Decision Engine recommendation generation for all services...")
        for s_type, info in services_data.items():
            print(f"  Running recommendation strategy for {s_type.upper()}...")
            strategy_cls = info["strategy_class"]
            strategy = strategy_cls(db)
            recommendations = strategy.generate_recommendations(info["resource"])
            
            assert recommendations is not None
            assert "decision" in recommendations
            assert "savings" in recommendations
            print(f"    [OK] Decision: '{recommendations['decision']}' with savings: {recommendations['savings']:.2f}")

    finally:
        db.close()
        # Clean up
        for d in [temp_dir, models_dir, eval_reports_dir]:
            if os.path.exists(d):
                shutil.rmtree(d, ignore_errors=True)

    print("\n=== Verification Successful! All EC2, S3, and Lambda runtime integration checks passed. ===")

if __name__ == "__main__":
    run_runtime_verification()
