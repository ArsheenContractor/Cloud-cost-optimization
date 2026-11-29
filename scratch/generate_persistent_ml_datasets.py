import os
import sys
import shutil
import json
from datetime import datetime, timezone

# Ensure parent directory is in python path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend")))

from app.database import SessionLocal
from app.collector.aws_collector import sync_aws_data
from app.preprocessing.data_processor import preprocess_raw_telemetry
from app.ml.config import DatasetConfig, LabelConfig
from app.ml.registry import DatasetRegistry
from app.ml.labels import LabelRegistry
from app.ml.export.csv_exporter import CSVDatasetExporter
from app.ml.export.parquet_exporter import ParquetDatasetExporter
from app.models import ProcessedMetric

def generate_persistent_datasets():
    print("=== Generating Persistent ML Datasets for EC2, S3, and Lambda ===")
    
    db = SessionLocal()
    try:
        # 1. Populate/Verify database telemetry
        print("\n1. Verifying Database Telemetry...")
        processed_count = db.query(ProcessedMetric).count()
        if processed_count == 0:
            print("Database has no preprocessed metrics. Syncing and preprocessing telemetry...")
            sync_aws_data(db)
            preprocess_raw_telemetry(db)
            print("[OK] Telemetry initialized.")
        else:
            print(f"[OK] Found {processed_count} preprocessed metrics in the database.")

        # 2. Configs mapping to permanent backend/datasets folder
        target_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend", "datasets"))
        os.makedirs(target_dir, exist_ok=True)
        print(f"Target datasets directory: {target_dir}")

        # Configure windows matching telemetry length
        feat_config = DatasetConfig(
            observation_window_value=12,
            observation_window_unit="hours",
            observation_stride_value=4,
            observation_stride_unit="hours",
            dataset_version="1.0.0",
            feature_version="1.0.0",
            export_format="csv",
            output_location=target_dir
        )

        label_config = LabelConfig(
            label_evaluation_window_value=6,
            label_evaluation_window_unit="hours",
            min_future_telemetry_coverage=0.80,
            label_version="1.0.0",
            label_generation_method="oracle_future_window",
            output_location=target_dir
        )

        services = ["ec2", "s3", "lambda"]
        csv_exporter = CSVDatasetExporter()
        parquet_exporter = ParquetDatasetExporter()

        # 3. Generate Features and Labels for train, validation, test splits
        for service in services:
            print(f"\n--- Processing AWS {service.upper()} ---")
            builder_cls = DatasetRegistry.get_builder(service)
            labeler_cls = LabelRegistry.get_labeler(service)
            
            for format_name, exporter in [("csv", csv_exporter), ("parquet", parquet_exporter)]:
                feat_config.export_format = format_name
                builder = builder_cls(db, feat_config, exporter)
                labeler = labeler_cls(db, label_config)

                for split in ["train", "validation", "test"]:
                    try:
                        # A. Generate and save feature dataset split
                        print(f"  Generating feature dataset split '{split}' ({format_name.upper()})...")
                        feat_res = builder.generate_dataset(split)
                        feat_path = feat_res["file_path"]
                        print(f"    Exported features: {feat_path}")

                        # B. Generate and save label dataset split
                        print(f"  Generating label dataset split '{split}' ({format_name.upper()})...")
                        label_res = labeler.generate_labels(
                            feat_path,
                            expected_feature_ver="1.0.0",
                            expected_dataset_ver="1.0.0",
                            split=split
                        )
                        print(f"    Exported labels: {label_res['file_path']}")
                    except PermissionError as e:
                        print(f"\n[ERROR] Permission Denied: {str(e)}")
                        print("  Please close any open editors, Excel sheets, or CSV viewers displaying files in backend/datasets/ and run this script again.\n")
                        sys.exit(1)

        print("\n=== Dataset Export Completed Successfully! ===")
        print(f"All files have been persistently written to: {target_dir}")

    finally:
        db.close()

if __name__ == "__main__":
    generate_persistent_datasets()
