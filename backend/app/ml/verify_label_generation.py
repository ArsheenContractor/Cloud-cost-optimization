import os
import shutil
import json
import pandas as pd
from datetime import datetime, timezone, timedelta
from app.database import SessionLocal
from app.collector.aws_collector import sync_aws_data
from app.preprocessing.data_processor import preprocess_raw_telemetry
from app.ml.config import LabelConfig
from app.ml.labels import LabelRegistry
from app.ml.labels.base_labeler import LabelValidationError
from app.models import ProcessedMetric, CloudResource

def run_label_verification():
    print("=== Sprint 8B.3: Label Generation Pipeline Verification ===")
    
    db = SessionLocal()
    try:
        # 1. Ensure Telemetry Data Presence
        print("\n1. Checking Telemetry Data Presence...")
        processed_count = db.query(ProcessedMetric).count()
        if processed_count == 0:
            print("No processed metrics found. Syncing and preprocessing telemetry...")
            sync_aws_data(db)
            preprocess_raw_telemetry(db)
            print("[OK] Telemetry data populated.")
        else:
            print(f"[OK] Reusing existing {processed_count} preprocessed metrics in the database.")

        # 2. Configure Labeling
        print("\n2. Configuring Labeling Parameters...")
        # Evaluation window configured to 6 hours lookforward (cadence: hourly, min coverage: 90%)
        # This matches the mock telemetry timeline in verification
        config = LabelConfig(
            label_evaluation_window_value=6,
            label_evaluation_window_unit="hours",
            min_future_telemetry_coverage=0.80,  # 80% coverage check
            label_version="3.0.0",
            label_generation_method="oracle_future_window",
            output_location="./verification_labels_output"
        )
        print("[OK] Configured evaluation lookforward window L and coverage limits.")

        # Clean up output and temp folders
        temp_input_dir = "./verification_features_input"
        if os.path.exists(temp_input_dir):
            shutil.rmtree(temp_input_dir)
        os.makedirs(temp_input_dir, exist_ok=True)
        
        if os.path.exists(config.output_location):
            shutil.rmtree(config.output_location)

        # 3. Create Mock Feature Datasets for EC2, S3, and Lambda
        print("\n3. Creating Mock Feature Datasets & Metadata...")
        
        # We fetch active resources to construct realistic rows
        resources = db.query(CloudResource).all()
        
        # We need a timestamp that has at least 6 hours of future telemetry
        # Mock telemetry is written up to current sync time, so we select a timestamp
        # about 12 hours before the latest processed metric timestamp to ensure lookforward exists
        latest_metric = db.query(ProcessedMetric).order_by(ProcessedMetric.timestamp.desc()).first()
        if not latest_metric:
            raise ValueError("No processed metrics found to establish baseline timestamps.")
            
        base_timestamp = latest_metric.timestamp - timedelta(hours=10)
        if base_timestamp.tzinfo is None:
            base_timestamp = base_timestamp.replace(tzinfo=timezone.utc)

        services = ["ec2", "s3", "lambda"]
        mock_feature_paths = {}

        for service in services:
            service_res = [r for r in resources if r.resource_type == service]
            if not service_res:
                continue
                
            # Create features list
            features = []
            if service == "ec2":
                features = ["cpu_util_mean", "cpu_util_max", "cpu_util_min", "mem_util_mean", "storage_util_mean"]
            elif service == "s3":
                features = ["bucket_size_mb_mean", "objects_count_mean", "api_requests_mean"]
            elif service == "lambda":
                features = ["invocations_sum", "duration_ms_mean", "peak_mem_util"]

            # Create mock feature rows
            rows = []
            for res in service_res:
                row = {
                    "resource_id": res.resource_id,
                    "window_end_time": base_timestamp.isoformat()
                }
                for f in features:
                    row[f] = 10.0  # mock value
                rows.append(row)

            # Save mock feature file
            feat_df = pd.DataFrame(rows)
            feat_csv_path = os.path.join(temp_input_dir, f"dataset_{service}_train.csv")
            feat_df.to_csv(feat_csv_path, index=False)
            
            # Save companion metadata JSON
            meta_path = feat_csv_path.replace(".csv", "_metadata.json")
            meta_content = {
                "feature_version": "2.0.0",
                "dataset_version": "2.0.0",
                "service_type": service,
                "dataset_split": "train",
                "features_list": features,
                "label_columns": []
            }
            with open(meta_path, "w") as f:
                json.dump(meta_content, f, indent=2)
                
            mock_feature_paths[service] = feat_csv_path
            print(f"  - Created mock features for {service}: {feat_csv_path}")

        # 4. Resolve Labelers
        print("\n4. Resolving Labelers from Registry...")
        ec2_labeler_cls = LabelRegistry.get_labeler("ec2")
        s3_labeler_cls = LabelRegistry.get_labeler("s3")
        lambda_labeler_cls = LabelRegistry.get_labeler("lambda")
        print("[OK] Service specific labelers resolved.")

        # 5. Run EC2 Label Generation
        print("\n5. Testing EC2 Labeler Pipeline...")
        ec2_labeler = ec2_labeler_cls(db, config)
        
        # Test version check failure (fast-fail)
        try:
            # Running with wrong expected versions should raise LabelValidationError
            ec2_labeler.generate_labels(mock_feature_paths["ec2"], expected_feature_ver="9.9.9", expected_dataset_ver="2.0.0")
            raise AssertionError("Version mismatch should have raised a validation error.")
        except LabelValidationError as e:
            assert "Feature version mismatch" in str(e)
            print(f"[OK] Fast-fail version mismatch check verified: {str(e)}")

        # Run with correct versions
        res_ec2 = ec2_labeler.generate_labels(
            mock_feature_paths["ec2"], 
            expected_feature_ver="2.0.0", 
            expected_dataset_ver="2.0.0",
            split="train"
        )
        assert res_ec2["status"] == "success"
        assert res_ec2["labeled_samples"] > 0
        print(f"[OK] EC2 labels generated and validated successfully.")

        # Assert output CSV and JSON metadata are created
        exported_csv = res_ec2["file_path"]
        assert os.path.exists(exported_csv)
        
        exported_meta = exported_csv.replace(".csv", "_metadata.json")
        assert os.path.exists(exported_meta)
        with open(exported_meta, "r") as f:
            meta = json.load(f)
            assert meta["label_version"] == "3.0.0"
            assert "exclusion_metrics" in meta
            assert "distribution_statistics" in meta
            assert "utilization_profile_counts" in meta["distribution_statistics"]
        print("[OK] EC2 labels metadata verified (includes exclusion metrics and class distribution summaries).")

        # 6. Run S3 Label Generation
        print("\n6. Testing S3 Labeler Pipeline...")
        s3_labeler = s3_labeler_cls(db, config)
        res_s3 = s3_labeler.generate_labels(
            mock_feature_paths["s3"],
            expected_feature_ver="2.0.0",
            expected_dataset_ver="2.0.0",
            split="train"
        )
        assert res_s3["status"] == "success"
        print("[OK] S3 labels generated and validated successfully.")

        # 7. Run Lambda Label Generation
        print("\n7. Testing Lambda Labeler Pipeline...")
        lambda_labeler = lambda_labeler_cls(db, config)
        res_lambda = lambda_labeler.generate_labels(
            mock_feature_paths["lambda"],
            expected_feature_ver="2.0.0",
            expected_dataset_ver="2.0.0",
            split="train"
        )
        assert res_lambda["status"] == "success"
        print("[OK] Lambda labels generated and validated successfully.")

        # 8. Test Join Verification & Validation checks
        print("\n8. Verifying Join Integrity & Data Validation...")
        df_feats_ec2 = pd.read_csv(mock_feature_paths["ec2"])
        df_labels_ec2 = pd.read_csv(exported_csv)
        
        # Join check
        merged = pd.merge(df_labels_ec2, df_feats_ec2, on=["resource_id", "window_end_time"])
        assert len(merged) == len(df_labels_ec2)
        print("[OK] Deterministic join on (resource_id, window_end_time) verified successfully.")

        # Clean up temp inputs and outputs
        if os.path.exists(temp_input_dir):
            shutil.rmtree(temp_input_dir)
        if os.path.exists(config.output_location):
            shutil.rmtree(config.output_location)

        print("\n=== Verification Successful! All label generation checks passed. ===")

    finally:
        db.close()

if __name__ == "__main__":
    run_label_verification()
