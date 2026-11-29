import os
import json
import pandas as pd
import sys
from datetime import datetime, timezone, timedelta

# Ensure parent directory is in python path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend")))

from app.database import SessionLocal
from app.ml.config import DatasetConfig, LabelConfig
from app.ml.registry import DatasetRegistry
from app.ml.labels import LabelRegistry
from app.ml.export.csv_exporter import CSVDatasetExporter

def demonstrate():
    db = SessionLocal()
    try:
        # Define output directory
        output_dir = "./demo_datasets"
        if os.path.exists(output_dir):
            import shutil
            shutil.rmtree(output_dir)
        os.makedirs(output_dir, exist_ok=True)
        
        # 1. Setup configs
        # Configure a 12-hour observation window and a 6-hour lookforward window
        feature_config = DatasetConfig(
            observation_window_value=12,
            observation_window_unit="hours",
            observation_stride_value=4,
            observation_stride_unit="hours",
            dataset_version="2.0.0",
            feature_version="2.0.0",
            export_format="csv",
            output_location=output_dir
        )
        
        label_config = LabelConfig(
            label_evaluation_window_value=6,
            label_evaluation_window_unit="hours",
            min_future_telemetry_coverage=0.80,
            label_version="1.0.0",
            label_generation_method="oracle_future_window",
            output_location=output_dir
        )

        # 2. Generate features
        csv_exporter = CSVDatasetExporter()
        ec2_builder_cls = DatasetRegistry.get_builder("ec2")
        ec2_builder = ec2_builder_cls(db, feature_config, csv_exporter)
        
        # Generate train features
        print("Generating EC2 Feature Dataset...")
        feat_res = ec2_builder.generate_dataset("train")
        feat_path = feat_res["file_path"]
        
        # 3. Generate labels
        ec2_labeler_cls = LabelRegistry.get_labeler("ec2")
        ec2_labeler = ec2_labeler_cls(db, label_config)
        
        print("Generating EC2 Label Dataset...")
        label_res = ec2_labeler.generate_labels(
            feat_path,
            expected_feature_ver="2.0.0",
            expected_dataset_ver="2.0.0",
            split="train"
        )
        label_path = label_res["file_path"]

        # 4. Read datasets
        df_features = pd.read_csv(feat_path)
        df_labels = pd.read_csv(label_path)

        print("\n=== 1. FEATURE DATASET SCHEMA ===")
        for col, dtype in zip(df_features.columns, df_features.dtypes):
            print(f"  {col:<30} : {dtype}")

        print("\n=== 2. LABEL DATASET SCHEMA ===")
        for col, dtype in zip(df_labels.columns, df_labels.dtypes):
            print(f"  {col:<30} : {dtype}")

        # 5. Display Metadata JSON
        label_meta_path = label_path.replace(".csv", "_metadata.json")
        print("\n=== 3. GENERATED LABEL METADATA JSON ===")
        with open(label_meta_path, "r") as f:
            print(json.dumps(json.load(f), indent=2))

        # 6. Verify Join
        print("\n=== 4. VERIFYING JOIN INTEGRITY ===")
        print(f"Feature Rows : {len(df_features)}")
        print(f"Label Rows   : {len(df_labels)}")
        
        # Merge
        merged = pd.merge(df_features, df_labels, on=["resource_id", "window_end_time"], suffixes=("_feat", "_label"))
        print(f"Merged Rows  : {len(merged)}")
        
        # Print a sample of the join
        if not merged.empty:
            print("\nSample Join Result (First 3 rows):")
            sample_cols = [
                "resource_id", "window_end_time", 
                "cpu_util_mean", "mem_util_mean", 
                "utilization_profile", "optimization_potential", "performance_risk"
            ]
            print(merged[sample_cols].head(3).to_string(index=False))

        # Clean up
        import shutil
        shutil.rmtree(output_dir)

    finally:
        db.close()

if __name__ == "__main__":
    demonstrate()
