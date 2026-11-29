import sys
import os
import time
from datetime import datetime, timezone, timedelta
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend")))

from app.database import SessionLocal
from app.config import settings
from app.collector.aws_collector import sync_aws_data, EC2Collector, S3Collector, LambdaCollector
from app.preprocessing.data_processor import preprocess_raw_telemetry
from app.rules.rule_evaluator import evaluate_business_rules
from app.decision.decision_engine import generate_remediation_decisions
from app.policy.policy_engine import validate_decisions_against_policies
from app.automation.automation_engine import calculate_roi_aggregates
from app.services.scheduler import progress_tracker, run_pipeline_sync

def profile_sync_breakdown():
    db = SessionLocal()
    try:
        print("="*70)
        print("PIPELINE PERFORMANCE INSTRUMENTATION & BENCHMARKING")
        print("="*70)
        
        t0 = time.time()
        
        # 1. AWS Auth Session Init
        t_auth_start = time.time()
        import boto3
        session = boto3.Session(
            aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
            aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
            region_name=settings.AWS_DEFAULT_REGION
        )
        t_auth_ms = (time.time() - t_auth_start) * 1000
        print(f"1. AWS Boto3 Session Init: {t_auth_ms:.2f} ms")
        
        # 2. EC2 Sync
        t_ec2_start = time.time()
        ec2_coll = EC2Collector(db, is_mock=False)
        ec2_res = ec2_coll.sync()
        t_ec2_ms = (time.time() - t_ec2_start) * 1000
        print(f"2. EC2 Sync (Describe + CW Metrics + DB Inserts): {t_ec2_ms:.2f} ms | Result: {ec2_res}")
        
        # 3. S3 Sync
        t_s3_start = time.time()
        s3_coll = S3Collector(db, is_mock=False)
        s3_res = s3_coll.sync()
        t_s3_ms = (time.time() - t_s3_start) * 1000
        print(f"3. S3 Sync (List + Location + Tagging + CW Metrics + DB Inserts): {t_s3_ms:.2f} ms | Result: {s3_res}")
        
        # 4. Lambda Sync
        t_lambda_start = time.time()
        lambda_coll = LambdaCollector(db, is_mock=False)
        lambda_res = lambda_coll.sync()
        t_lambda_ms = (time.time() - t_lambda_start) * 1000
        print(f"4. Lambda Sync (List + Tags + CW Metrics + DB Inserts): {t_lambda_ms:.2f} ms | Result: {lambda_res}")
        
        # 5. Preprocessing
        t_pre_start = time.time()
        preprocess_raw_telemetry(db)
        t_pre_ms = (time.time() - t_pre_start) * 1000
        print(f"5. Data Preprocessing (Full History Fetch + Pivot + Upsert): {t_pre_ms:.2f} ms")
        
        # 6. Rule Engine
        t_rule_start = time.time()
        evaluate_business_rules(db)
        t_rule_ms = (time.time() - t_rule_start) * 1000
        print(f"6. Rule Engine Evaluation: {t_rule_ms:.2f} ms")
        
        # 7. Decision Engine
        t_dec_start = time.time()
        generate_remediation_decisions(db)
        t_dec_ms = (time.time() - t_dec_start) * 1000
        print(f"7. Decision Engine Generation & Scoring: {t_dec_ms:.2f} ms")
        
        # 8. Policy Engine
        t_pol_start = time.time()
        validate_decisions_against_policies(db)
        t_pol_ms = (time.time() - t_pol_start) * 1000
        print(f"8. Policy Engine Compliance Evaluation: {t_pol_ms:.2f} ms")
        
        # 9. ROI Refresh
        t_roi_start = time.time()
        calculate_roi_aggregates(db)
        t_roi_ms = (time.time() - t_roi_start) * 1000
        print(f"9. ROI Aggregation Refresh: {t_roi_ms:.2f} ms")
        
        total_pipeline_ms = (time.time() - t0) * 1000
        print(f"\nTOTAL PIPELINE DURATION: {total_pipeline_ms:.2f} ms ({total_pipeline_ms/1000:.2f} s)")

    finally:
        db.close()

if __name__ == "__main__":
    profile_sync_breakdown()
