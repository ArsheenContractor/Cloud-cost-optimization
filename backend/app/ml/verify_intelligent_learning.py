import os
import sys
import shutil
import json
import numpy as np
import pandas as pd
from datetime import datetime, timezone, timedelta

# Ensure backend directory is in python path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import (
    CloudResource,
    OptimizationCandidate,
    OptimizationDecision,
    AutomationAuditLog,
    RecommendationFeedback
)
from app.assessment import ResourceAssessment
from app.ml.learning.feedback_logger import FeedbackLogger
from app.ml.learning.savings_attributor import sync_realized_savings
from app.ml.learning.drift_detector import detect_drift, calculate_psi
from app.ml.learning.lineage_tracker import get_lineage_report
from app.ml.learning.retraining_prep import prepare_retraining_data
from app.ml.learning.monitor import get_performance_metrics

def run_intelligent_learning_verification():
    print("=== Sprint 9: Intelligent Learning Integration Verification ===")
    
    # 1. Setup folders
    temp_dir = "./verification_run_temp_s9"
    models_dir = os.path.join(temp_dir, "models")
    datasets_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "datasets"))
    retrain_dir = os.path.join(datasets_dir, "retraining")
    
    for d in [temp_dir, models_dir]:
        if os.path.exists(d):
            shutil.rmtree(d, ignore_errors=True)
        os.makedirs(d, exist_ok=True)

    # 2. Setup SQLite database session
    db_path = os.path.join(temp_dir, "test_learning.db")
    engine = create_engine(f"sqlite:///{db_path}")
    SessionLocal = sessionmaker(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()

    try:
        # Write mock model metadata
        for target in ["utilization_profile", "optimization_potential", "performance_risk"]:
            meta_content = {
                "model_version": "1.0.0",
                "train_timestamp": "2026-07-15T00:00:00Z",
                "service_type": "ec2",
                "target_name": target,
                "ordered_features": ["cpu_util_mean", "cpu_util_max", "net_total_mb_mean"],
                "categorical_encodings": {},
                "hyperparameters": {"dataset_version": "1.0.0", "feature_version": "1.0.0"},
                "evaluation_metrics": {},
                "feature_importance": {}
            }
            with open(os.path.join(models_dir, f"model_ec2_{target}_1.0.0_metadata.json"), "w") as f:
                json.dump(meta_content, f, indent=2)

        # 3. Seed Cloud Resource
        print("\n1. Seeding mock resources and candidates...")
        resource = CloudResource(
            resource_id="i-test-ec2-0",
            resource_type="ec2",
            state="running",
            region="us-east-1",
            service_metadata={"instance_type": "t3.micro"},
            tags={"Environment": "production"}
        )
        db.add(resource)
        
        candidate = OptimizationCandidate(
            instance_id="i-test-ec2-0",
            rule_name="Idle Resource",
            severity="High",
            finding_reason="Idle cpu",
            is_active=True,
            metrics_summary={"avg_cpu": 2.5, "peak_cpu": 4.0, "network_total_mb": 150.0}
        )
        db.add(candidate)
        db.commit()

        # 4. Lifecycle State Transition Test
        print("\n2. Verifying recommendation lifecycle state transitions...")
        assessment = ResourceAssessment(
            utilization_profile="Inactive",
            performance_risk_score=0.05,
            optimization_potential_score=0.95,
            confidence=0.90,
            telemetry_summary={"cpu_util_mean": 2.5, "cpu_util_max": 4.0, "net_total_mb_mean": 12.5},
            telemetry_used_str="ML Inference succeeded.",
            ml_applied=True,
            model_provenance={
                "utilization_profile": {"model_version": "1.0.0"}
            },
            probabilities={"Inactive": 0.90, "Low_Utility": 0.05, "Steady": 0.05}
        )

        decision = OptimizationDecision(
            instance_id="i-test-ec2-0",
            candidate_id=candidate.id,
            decision="Recommend Stop",
            rank_priority=1,
            estimated_monthly_savings=15.0,
            rationale="Idle resource candidate",
            confidence_score=0.90,
            risk_level="Low",
            is_active=True
        )
        db.add(decision)
        db.commit()

        # Log initial Generated state
        feedback = FeedbackLogger.log_initial_decision(
            db=db,
            decision_id=decision.id,
            resource=resource,
            assessment=assessment,
            predicted_savings=decision.estimated_monthly_savings,
            models_dir=models_dir
        )
        
        assert feedback is not None
        assert feedback.outcome == "Generated"
        assert feedback.model_version == "1.0.0"
        assert feedback.dataset_version == "1.0.0"
        assert feedback.prediction_timestamp is not None
        assert feedback.features.get("cpu_util_mean") == 2.5
        assert feedback.predictions.get("utilization_profile") == "Inactive"
        print("  [OK] Successfully logged initial decision (Outcome: Generated)")

        # Transition to Accepted
        feedback = FeedbackLogger.transition_outcome(
            db=db,
            decision_id=decision.id,
            outcome="Accepted",
            reason_code="OPERATOR_APPROVED",
            reason_details="Approved by team leader"
        )
        assert feedback.outcome == "Accepted"
        assert feedback.reason_code == "OPERATOR_APPROVED"
        assert feedback.reason_details == "Approved by team leader"
        print("  [OK] Successfully transitioned to Accepted")

        # Transition to Executed
        feedback = FeedbackLogger.transition_outcome(
            db=db,
            decision_id=decision.id,
            outcome="Executed",
            reason_code="EXECUTION_SUCCESS"
        )
        assert feedback.outcome == "Executed"
        assert feedback.reason_code == "EXECUTION_SUCCESS"
        print("  [OK] Successfully transitioned to Executed")

        # 5. Expiry Policy Test (30 days cutoff)
        print("\n3. Verifying recommendation 30-day expiry policy...")
        expired_decision = OptimizationDecision(
            instance_id="i-test-ec2-0",
            decision="Recommend Stop",
            rank_priority=2,
            estimated_monthly_savings=10.0,
            rationale="Old candidate",
            is_active=False
        )
        db.add(expired_decision)
        db.commit()

        expired_feedback = RecommendationFeedback(
            decision_id=expired_decision.id,
            resource_id="i-test-ec2-0",
            resource_type="ec2",
            model_version="1.0.0",
            dataset_version="1.0.0",
            features={"cpu_util_mean": 1.0},
            predictions={"utilization_profile": "Inactive"},
            outcome="Generated",
            predicted_savings=10.0,
            realized_savings=0.0,
            created_at=datetime.now(timezone.utc) - timedelta(days=35) # 35 days ago
        )
        db.add(expired_feedback)
        db.commit()

        # Run sweep
        swept_count = FeedbackLogger.sweep_expired_recommendations(db, threshold_days=30)
        assert swept_count == 1
        
        db.refresh(expired_feedback)
        assert expired_feedback.outcome == "Expired"
        assert expired_feedback.reason_code == "RECOMMENDATION_EXPIRED"
        print("  [OK] Old pending recommendations successfully expired.")

        # 6. Savings Realization Attribution Test
        print("\n4. Verifying realized savings attribution methodology...")
        # Seed successful stop and start logs to calculate duration
        # Stopped 10 hours ago, started 2 hours ago => 8 stopped hours
        now_time = datetime.now(timezone.utc)
        log_stop = AutomationAuditLog(
            instance_id="i-test-ec2-0",
            action="STOP",
            status="SUCCESS",
            execution_type="AUTOMATED",
            operator="System",
            details="Successfully stopped instance.",
            created_at=now_time - timedelta(hours=10)
        )
        log_start = AutomationAuditLog(
            instance_id="i-test-ec2-0",
            action="START",
            status="SUCCESS",
            execution_type="AUTOMATED",
            operator="System",
            details="Successfully started instance.",
            created_at=now_time - timedelta(hours=2)
        )
        db.add(log_stop)
        db.add(log_start)
        db.commit()

        # Sync savings
        res_sync = sync_realized_savings(db)
        db.refresh(feedback)
        
        # t3.micro rate is $0.0104/hr, stopped for 8 hours => 0.0832 (rounded to 0.08)
        expected_savings = round(8.0 * 0.0104, 2)
        assert feedback.realized_savings == expected_savings
        assert feedback.attribution_method == "EC2_STOPPED_HOURS"
        print(f"  [OK] EC2 Realized Savings synced: ${feedback.realized_savings:.2f} (Expected: ${expected_savings:.2f})")

        # Test S3 prorated savings (182.5 hours elapsed since delete success => exactly 25% of month)
        s3_decision = OptimizationDecision(
            instance_id="s3-bucket-0",
            decision="Recommend Delete Bucket",
            rank_priority=3,
            estimated_monthly_savings=20.0,
            rationale="Empty bucket",
            is_active=True
        )
        db.add(s3_decision)
        db.commit()

        s3_feedback = RecommendationFeedback(
            decision_id=s3_decision.id,
            resource_id="s3-bucket-0",
            resource_type="s3",
            model_version="1.0.0",
            dataset_version="1.0.0",
            features={"bucket_size_mb_mean": 0.0},
            predictions={"utilization_profile": "Inactive"},
            outcome="Executed",
            predicted_savings=20.0,
            realized_savings=0.0,
            updated_at=now_time - timedelta(hours=182.5)
        )
        db.add(s3_feedback)
        
        # Seed execution success audit log 182.5 hours ago
        log_s3 = AutomationAuditLog(
            instance_id="s3-bucket-0",
            action="DELETE",
            status="SUCCESS",
            execution_type="AUTOMATED",
            operator="System",
            details="Successfully deleted bucket.",
            created_at=now_time - timedelta(hours=182.5)
        )
        db.add(log_s3)
        db.commit()

        # Sync realized savings
        sync_realized_savings(db)
        db.refresh(s3_feedback)
        
        # 182.5 / 730 = 0.25. 25% of $20.0 = $5.0
        assert s3_feedback.realized_savings == 5.0
        assert s3_feedback.attribution_method == "S3_ACCUMULATION"
        print(f"  [OK] S3 Realized Savings synced: ${s3_feedback.realized_savings:.2f} (Expected: $5.00)")

        # 7. Drift Detection Sample Size Threshold Test
        print("\n5. Verifying drift detection threshold guardrail...")
        # Run drift with < 100 samples
        drift_res_fail = detect_drift(db, "ec2", min_samples=100)
        assert drift_res_fail["status"] == "Insufficient Samples"
        assert len(drift_res_fail["feature_drift"]) == 0
        print("  [OK] Drift detection successfully blocked when samples < 100.")

        # Seed 105 mock records to meet threshold
        print("  Seeding 105 mock records for drift PSI calculation...")
        for i in range(105):
            # Introduce slight shift (e.g. cpu_util_mean = 1.45 standard, but we'll shift some to 15.0 to detect drift)
            cpu_val = 1.4589 if i % 10 != 0 else 15.0
            db.add(RecommendationFeedback(
                decision_id=1000 + i,
                resource_id=f"i-mock-drift-{i}",
                resource_type="ec2",
                model_version="1.0.0",
                dataset_version="1.0.0",
                features={"cpu_util_mean": cpu_val, "cpu_util_max": 2.0, "net_total_mb_mean": 0.0002},
                predictions={"utilization_profile": "Inactive", "optimization_potential_score": 0.75, "performance_risk_score": 0.0},
                outcome="Executed",
                predicted_savings=5.0,
                realized_savings=0.0
            ))
        db.commit()

        # Run drift with 100 sample threshold (should succeed)
        drift_res_pass = detect_drift(db, "ec2", min_samples=100)
        assert drift_res_pass["status"] == "Success"
        assert len(drift_res_pass["feature_drift"]) > 0
        assert len(drift_res_pass["prediction_drift"]) > 0
        print("  [OK] Drift detection succeeded and computed PSI for features and predictions.")

        # 8. Retraining Dataset Prep Test
        print("\n6. Verifying retraining dataset preparation...")
        retrain_res = prepare_retraining_data(db, "ec2")
        assert retrain_res["status"] == "success"
        assert retrain_res["file_path"] is not None
        assert os.path.exists(retrain_res["file_path"])
        
        # Verify CSV contents
        df_retrain = pd.read_csv(retrain_res["file_path"])
        assert "outcome" in df_retrain.columns
        assert "reason_code" in df_retrain.columns
        assert "reason_details" not in df_retrain.columns # Audit-only omitted
        assert "feature_cpu_util_mean" in df_retrain.columns
        assert "pred_utilization_profile" in df_retrain.columns
        print("  [OK] Retraining dataset successfully prepared (reason_details omitted, feature/predictions flattened).")

        # 9. Model Lineage Test
        print("\n7. Verifying model lineage tracking...")
        lineage_res = get_lineage_report(db, models_dir=models_dir)
        assert len(lineage_res["lineage_records"]) > 0
        
        record = lineage_res["lineage_records"][0]
        assert record["service_type"] == "ec2"
        assert record["model_version"] == "1.0.0"
        assert record["train_timestamp"] == "2026-07-15T00:00:00Z"
        assert record["training_dataset_version"] == "1.0.0"
        assert record["feedback_dataset_version"] == "feedback-1.0.0"
        print("  [OK] Model lineage successfully constructed with training timestamp.")

        # 10. Model Performance Monitoring Test
        print("\n8. Verifying model performance monitoring...")
        perf_metrics = get_performance_metrics(db)
        assert perf_metrics["decision_count"] > 0
        assert perf_metrics["fallback_rate_percent"] >= 0.0
        assert perf_metrics["average_confidence_percent"] > 0.0
        assert perf_metrics["total_predicted_savings"] > 0.0
        print("  [OK] Performance monitoring KPIs calculated successfully.")

    finally:
        db.close()
        # Clean up temporary test folder and retraining output files
        if os.path.exists(temp_dir):
            shutil.rmtree(temp_dir, ignore_errors=True)
        # Clean up retraining CSV files created during test
        for service in ["ec2", "s3", "lambda"]:
            feedback_csv = os.path.join(retrain_dir, f"retrain_{service}_feedback.csv")
            if os.path.exists(feedback_csv):
                os.remove(feedback_csv)

    print("\n=== Verification Successful! All Sprint 9 Intelligent Learning features verified. ===")

if __name__ == "__main__":
    run_intelligent_learning_verification()
