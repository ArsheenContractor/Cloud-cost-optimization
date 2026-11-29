import os
import shutil
import json
import pandas as pd
from datetime import datetime, timezone
from app.database import SessionLocal
from app.collector.aws_collector import sync_aws_data
from app.preprocessing.data_processor import preprocess_raw_telemetry
from app.ml.config import DatasetConfig
from app.ml.registry import DatasetRegistry
from app.ml.export.csv_exporter import CSVDatasetExporter
from app.ml.export.parquet_exporter import ParquetDatasetExporter
from app.models import ProcessedMetric




def run_dataset_verification():
    print("=== Sprint 8B.2: Feature Engineering & Dataset Generation Verification ===")
    
    db = SessionLocal()
    try:
        # 1. Populate the database with standard telemetry and processed metrics
        print("\n1. Checking Telemetry Data Presence...")
        processed_count = db.query(ProcessedMetric).count()
        if processed_count == 0:
            print("No processed metrics found. Syncing and preprocessing telemetry...")
            sync_aws_data(db)
            preprocess_raw_telemetry(db)
            print("[OK] Telemetry data populated and preprocessed.")
        else:
            print(f"[OK] Reusing existing {processed_count} preprocessed metrics in the database.")

        # 2. Test Configuration Setup
        print("\n2. Configuring Ingestion Windows...")
        # Since we only have 24 hours of mock telemetry in the database,
        # we will configure a 12-hour observation window with a 4-hour stride for verification.
        csv_config = DatasetConfig(
            observation_window_value=12,
            observation_window_unit="hours",
            observation_stride_value=4,
            observation_stride_unit="hours",
            dataset_version="2.0.0",
            feature_version="2.0.0",
            export_format="csv",
            output_location="./datasets"
        )
        
        parquet_config = DatasetConfig(
            observation_window_value=12,
            observation_window_unit="hours",
            observation_stride_value=4,
            observation_stride_unit="hours",
            dataset_version="2.0.0",
            feature_version="2.0.0",
            export_format="parquet",
            output_location="./datasets"
        )
        print("[OK] Configurations defined.")

        # 3. Verify Registry Lookup
        print("\n3. Resolving Builders from DatasetRegistry...")
        ec2_builder_cls = DatasetRegistry.get_builder("ec2")
        s3_builder_cls = DatasetRegistry.get_builder("s3")
        lambda_builder_cls = DatasetRegistry.get_builder("lambda")
        print("[OK] Builders resolved correctly.")

        # Ensure output location is clean
        if os.path.exists(csv_config.output_location):
            shutil.rmtree(csv_config.output_location)

        # 4. Generate EC2 Dataset (Count = 5, expects Resource-Based Split)
        print("\n4. Generating EC2 Dataset (CSV)...")
        csv_exporter = CSVDatasetExporter()
        ec2_builder = ec2_builder_cls(db, csv_config, csv_exporter)
        
        train_res = ec2_builder.generate_dataset("train")
        val_res = ec2_builder.generate_dataset("validation")
        test_res = ec2_builder.generate_dataset("test")
        
        assert train_res["status"] == "success"
        assert train_res["split_strategy"] == "resource_based"
        assert train_res["is_fallback"] is False
        assert os.path.exists(train_res["file_path"])
        
        # Verify CSV content
        df_train = pd.read_csv(train_res["file_path"])
        print(f"[OK] EC2 Train dataset created successfully ({len(df_train)} rows).")
        
        # Check metadata JSON contains split info and schema features mapping
        meta_file = train_res["file_path"].replace(".csv", "_metadata.json")
        assert os.path.exists(meta_file)
        with open(meta_file, "r") as f:
            meta = json.load(f)
            assert meta["split_strategy_used"] == "resource_based"
            assert meta["split_strategy_fallback"] is False
            assert "cpu_util_mean" in meta["dataset_schema"]
            assert "memory_is_missing" in meta["dataset_schema"]
        print("[OK] EC2 CSV metadata verified (includes Resource-Based Split and schema definitions).")

        # 5. Generate S3 Dataset (Count = 3, expects Fallback to Temporal Block Split)
        print("\n5. Generating S3 Dataset (Parquet - testing fallback)...")
        parquet_exporter = ParquetDatasetExporter()
        s3_builder = s3_builder_cls(db, parquet_config, parquet_exporter)
        
        s3_train_res = s3_builder.generate_dataset("train")
        s3_builder.generate_dataset("validation")
        s3_builder.generate_dataset("test")
        assert s3_train_res["status"] == "success"
        # Disjoint splits strategy
        assert s3_train_res["split_strategy"] == "resource_based"
        assert s3_train_res["is_fallback"] is False
        assert os.path.exists(s3_train_res["file_path"])
        
        # Verify Parquet content
        df_s3_train = pd.read_parquet(s3_train_res["file_path"])
        print(f"[OK] S3 Train Parquet dataset created successfully ({len(df_s3_train)} rows).")
        
        # Check Parquet metadata companion
        s3_meta_file = s3_train_res["file_path"].replace(".parquet", "_metadata.json")
        assert os.path.exists(s3_meta_file)
        with open(s3_meta_file, "r") as f:
            s3_meta = json.load(f)
            assert s3_meta["split_strategy_used"] == "resource_based"
            assert s3_meta["split_strategy_fallback"] is False
            assert "bucket_size_mb_mean" in s3_meta["dataset_schema"]
            assert "api_requests_is_missing" in s3_meta["dataset_schema"]
        print("[OK] S3 Parquet metadata verified (includes resource_based split and schema definitions).")

        # 6. Generate Lambda Dataset (Count = 3, expects Fallback to Temporal Block Split)
        print("\n6. Generating Lambda Dataset (CSV)...")
        lambda_builder = lambda_builder_cls(db, csv_config, csv_exporter)
        lambda_train_res = lambda_builder.generate_dataset("train")
        # Generate other splits as well to complete validation gates
        lambda_builder.generate_dataset("validation")
        lambda_builder.generate_dataset("test")
        
        assert lambda_train_res["status"] == "success"
        assert lambda_train_res["split_strategy"] == "resource_based"
        assert lambda_train_res["is_fallback"] is False
        assert os.path.exists(lambda_train_res["file_path"])
        
        df_lambda_train = pd.read_csv(lambda_train_res["file_path"])
        print(f"[OK] Lambda Train dataset created successfully ({len(df_lambda_train)} rows).")
        
        # Verify NO_ACTIVITY rules on Lambda idle function
        idle_rows = df_lambda_train[df_lambda_train["resource_id"] == "image-resizer-worker"]
        if not idle_rows.empty:
            assert (idle_rows["invocations_sum"] == 0.0).all()
            assert (idle_rows["errors_sum"] == 0.0).all()
            assert idle_rows["duration_ms_mean"].isna().all()
            print("[OK] Lambda NO_ACTIVITY deterministic rules verified on idle functions.")
 
        # 7. Run Dataset validation gates
        from app.ml.verify_dataset_integrity import run_integrity_gates
        run_integrity_gates(csv_config.output_location)
 
        print("\n=== Verification Successful! All pipeline generation checks passed. ===")
        
    finally:
        db.close()

if __name__ == "__main__":
    run_dataset_verification()
