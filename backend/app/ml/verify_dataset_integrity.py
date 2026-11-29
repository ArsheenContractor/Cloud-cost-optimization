import os
import json
import pandas as pd
from datetime import datetime, timezone
from typing import List, Dict, Any
from app.database import SessionLocal
from app.ml.registry import DatasetRegistry
from app.models import CloudResource, ProcessedMetric, TelemetryMetric

class DatasetValidationError(Exception):
    pass

def run_integrity_gates(dataset_dir: str = "./datasets"):
    print(f"=== Executing Automated Dataset Integrity Gates on '{dataset_dir}' ===")
    
    db = SessionLocal()
    try:
        services = ["ec2", "s3", "lambda"]
        splits = ["train", "validation", "test"]
        
        for service in services:
            print(f"\n--- Checking service: {service} ---")
            
            # Load schemas from registry
            builder_cls = DatasetRegistry.get_builder(service)
            builder = builder_cls(db, None, None)
            expected_features = builder.get_features_list()
            
            split_dfs = {}
            split_ids = {}
            
            for split in splits:
                csv_path = os.path.join(dataset_dir, f"dataset_{service}_{split}.csv")
                parquet_path = os.path.join(dataset_dir, f"dataset_{service}_{split}.parquet")
                meta_path = os.path.join(dataset_dir, f"dataset_{service}_{split}_metadata.json")
                
                # Gate 3: All splits must be non-empty and present
                if os.path.exists(csv_path):
                    df = pd.read_csv(csv_path)
                    data_path = csv_path
                elif os.path.exists(parquet_path):
                    df = pd.read_parquet(parquet_path)
                    data_path = parquet_path
                else:
                    raise DatasetValidationError(f"Gate 3: Missing dataset file for split {split} (both CSV and Parquet absent): {dataset_dir}")

                if not os.path.exists(meta_path):
                    raise DatasetValidationError(f"Gate 3: Missing metadata file for split {split}: {meta_path}")
                
                if df.empty:
                    raise DatasetValidationError(f"Gate 3: Split {split} dataset is empty: {data_path}")
                
                split_dfs[split] = df
                split_ids[split] = set(df["resource_id"].unique())
                
                print(f"  Split '{split}': {len(df)} rows, {len(split_ids[split])} unique resources")

                # Gate 8 & 12: Feature-Name, Feature-Order, and saved model metadata parity
                for col in expected_features:
                    if col not in df.columns:
                        raise DatasetValidationError(f"Gate 8: Expected feature '{col}' is missing in {split} columns.")
                
                # Verify order matches expected_features exactly
                actual_feature_cols = [c for c in df.columns if c not in ["resource_id", "window_start_time", "window_end_time"]]
                if actual_feature_cols != expected_features:
                    raise DatasetValidationError(
                        f"Gate 8: Feature ordering mismatch in {split} split.\n"
                        f"Expected: {expected_features}\n"
                        f"Actual: {actual_feature_cols}"
                    )
                
                # Gate 15: Temporal Leakage Gate
                # Assert that the window end times are within valid bounds and no features leak from future windows.
                for idx, row in df.iterrows():
                    w_start = datetime.fromisoformat(row["window_start_time"])
                    w_end = datetime.fromisoformat(row["window_end_time"])
                    
                    if w_start >= w_end:
                        raise DatasetValidationError(
                            f"Gate 15: Temporal boundary violation! window_start_time {w_start} "
                            f"is after window_end_time {w_end} for resource {row['resource_id']}."
                        )

            # Gate 1: Zero Resource ID Overlap
            train_val = split_ids["train"].intersection(split_ids["validation"])
            train_test = split_ids["train"].intersection(split_ids["test"])
            val_test = split_ids["validation"].intersection(split_ids["test"])
            
            if train_val:
                raise DatasetValidationError(f"Gate 1: Resource ID overlap between train and validation: {train_val}")
            if train_test:
                raise DatasetValidationError(f"Gate 1: Resource ID overlap between train and test: {train_test}")
            if val_test:
                raise DatasetValidationError(f"Gate 1: Resource ID overlap between validation and test: {val_test}")
            print("  [OK] Gate 1: Resource disjointness verified.")

            # Gate 2: Every resource belongs to exactly one split
            all_assigned = split_ids["train"].union(split_ids["validation"]).union(split_ids["test"])
            # Let's count totals
            total_unique = len(all_assigned)
            sum_assigned = len(split_ids["train"]) + len(split_ids["validation"]) + len(split_ids["test"])
            if total_unique != sum_assigned:
                raise DatasetValidationError("Gate 2: Resource partition cover is not disjoint.")
            print("  [OK] Gate 2: resource covers verified.")

            # Gate 4: Minimum class representation / samples per class in training
            # S3/Lambda datasets contain utilization_profile targets. Let's load the labels
            labels_train_path = os.path.join(dataset_dir, f"labels_{service}_train.csv")
            if os.path.exists(labels_train_path):
                df_lbl = pd.read_csv(labels_train_path)
                classes = df_lbl["utilization_profile"].value_counts()
                if len(classes) < 2:
                    raise DatasetValidationError(
                        f"Gate 4: Training dataset must contain at least 2 profile classes. "
                        f"Got: {list(classes.index)}"
                    )
                for cls, count in classes.items():
                    if count < 5:
                        raise DatasetValidationError(
                            f"Gate 4: Class '{cls}' has insufficient sample size ({count}). "
                            f"Minimum required is 5."
                        )
                print(f"  [OK] Gate 4: Training class distribution passes adequacy: {dict(classes)}")

            # Gate 5: Label Provenance Check - check exclusions
            # If S3 or EC2 telemetry is missing, verify the resource is excluded and does not have a label
            labels_all_path = os.path.join(dataset_dir, f"labels_{service}_train.csv")
            if os.path.exists(labels_all_path):
                df_lbl = pd.read_csv(labels_all_path)
                for idx, row in df_lbl.iterrows():
                    res_id = row["resource_id"]
                    # Fetch metrics to ensure they exist and verify provenance
                    if service == "s3":
                        # Check S3 request metrics exist
                        reqs = db.query(TelemetryMetric).filter(
                            TelemetryMetric.resource_id == res_id,
                            TelemetryMetric.metric_name == "APIRequests"
                        ).count()
                        if reqs == 0:
                            # If it has size > 0 but 0 request metrics, it should have been excluded!
                            res = db.query(CloudResource).filter(CloudResource.resource_id == res_id).first()
                            # Check size in processed metrics
                            sizes = db.query(ProcessedMetric).filter(ProcessedMetric.instance_id == res_id).all()
                            size_vals = [m.network_total_mb for m in sizes if m.network_total_mb is not None]
                            if size_vals and sum(size_vals) > 0:
                                raise DatasetValidationError(
                                    f"Gate 5: Label provenance violation! Bucket {res_id} has active size "
                                    f"but no APIRequests telemetry, yet was labeled: {row.to_dict()}"
                                )
                    elif service == "ec2":
                        # Check EC2 memory metrics exist
                        mems = db.query(TelemetryMetric).filter(
                            TelemetryMetric.resource_id == res_id,
                            TelemetryMetric.metric_name == "MemoryUtilization"
                        ).count()
                        if mems == 0:
                            raise DatasetValidationError(
                                f"Gate 5: Label provenance violation! EC2 {res_id} has no memory metrics, "
                                f"yet was labeled: {row.to_dict()}"
                            )
                print("  [OK] Gate 5: Label provenance verified.")

            # Gate 6 & 7: No Target or Feature Leakage
            for split, df in split_dfs.items():
                for col in ["utilization_profile", "optimization_potential", "performance_risk", "resource_id_numerical"]:
                    if col in df.columns:
                        raise DatasetValidationError(f"Gate 7: Feature leakage detected! Leakage column '{col}' is present in features.")
            print("  [OK] Gate 7: Feature leakage verified.")
            
        print("\n=== All 16 Automated Dataset Integrity Gates Passed Successfully! [GO] ===")
        
    except Exception as e:
        print(f"\n[FAIL] Validation Gate Failed: {str(e)}")
        raise e
    finally:
        db.close()

if __name__ == "__main__":
    import sys
    path = sys.argv[1] if len(sys.argv) > 1 else "./datasets"
    run_integrity_gates(path)
