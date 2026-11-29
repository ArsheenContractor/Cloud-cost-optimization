import os
import shutil
import json
import pandas as pd
from datetime import datetime, timezone
from app.database import SessionLocal
from app.ml.config import TrainingConfig
from app.ml.training.trainer import ModelTrainer, ModelTrainingError

def run_training_verification():
    print("=== Sprint 8B.5: Model Training Pipeline Verification ===")
    
    # 1. Dependency Validation
    try:
        import xgboost as xgb
        import sklearn
        print(f"[OK] Found dependencies: XGBoost version={xgb.__name__}, Scikit-Learn version={sklearn.__name__}")
    except ImportError as e:
        print(f"[ERROR] Missing machine learning dependencies: {str(e)}")
        raise e

    # 2. Setup Config
    config = TrainingConfig(
        max_depth=3,
        learning_rate=0.1,
        n_estimators=10,
        model_version="2.0.0",
        output_location="./verification_models_output"
    )

    temp_dir = "./verification_training_temp"
    if os.path.exists(temp_dir):
        shutil.rmtree(temp_dir)
    os.makedirs(temp_dir, exist_ok=True)
    
    if os.path.exists(config.output_location):
        shutil.rmtree(config.output_location)

    # 3. Create Mock Data for EC2, S3, and Lambda
    print("\n1. Writing Train, Val, and Test Splits for All Services...")
    
    services_data = {
        "ec2": {
            "features": ["cpu_util_mean", "cpu_util_max", "architecture"],
            "categorical": ["architecture"]
        },
        "s3": {
            "features": ["bucket_size_mb_mean", "objects_count_mean", "region"],
            "categorical": ["region"]
        },
        "lambda": {
            "features": ["invocations_sum", "duration_ms_mean", "peak_mem_util"],
            "categorical": []
        }
    }

    mock_paths = {}

    for service, meta in services_data.items():
        mock_paths[service] = {}
        features = meta["features"]
        cat_cols = meta["categorical"]

        for split in ["train", "val", "test"]:
            # Generate 15 rows for train, 10 for val, 10 for test to ensure early stopping has enough rows
            n_rows = 15 if split == "train" else 10
            
            # Create feature matrix
            feat_rows = []
            for i in range(n_rows):
                row = {
                    "resource_id": f"res-{service}-{i}",
                    "window_end_time": "2026-07-15T00:00:00+00:00"
                }
                for col in features:
                    if col in cat_cols:
                        row[col] = "us-east-1" if i % 2 == 0 else "us-west-2"
                    else:
                        row[col] = 10.0 + i
                feat_rows.append(row)

            # Create labels matrix
            lbl_rows = []
            utilization_profiles = ["Inactive", "Low_Utility", "Steady", "Bursty", "Cyclic"]
            for i in range(n_rows):
                lbl_rows.append({
                    "resource_id": f"res-{service}-{i}",
                    "window_end_time": "2026-07-15T00:00:00+00:00",
                    "utilization_profile": utilization_profiles[i % 5],
                    "optimization_potential": 0.40 if i % 2 == 0 else 0.15,
                    "performance_risk": 0.05 if i % 2 == 0 else 0.85
                })

            feat_df = pd.DataFrame(feat_rows)
            lbl_df = pd.DataFrame(lbl_rows)

            feat_csv_path = os.path.join(temp_dir, f"dataset_{service}_{split}.csv")
            lbl_csv_path = os.path.join(temp_dir, f"labels_{service}_{split}.csv")
            
            feat_df.to_csv(feat_csv_path, index=False)
            lbl_df.to_csv(lbl_csv_path, index=False)

            mock_paths[service][f"{split}_feat"] = feat_csv_path
            mock_paths[service][f"{split}_lbl"] = lbl_csv_path

    print("[OK] Generated splits on disk.")

    # 4. Train Models for All 3 Services (creating 9 independent models total)
    print("\n2. Training Models for EC2, S3, and Lambda...")
    
    total_models_written = 0
    total_metadata_written = 0

    for service, meta in services_data.items():
        print(f"\n--- Training Pipeline for AWS {service.upper()} ---")
        trainer = ModelTrainer(service, meta["features"], config)
        
        splits = mock_paths[service]
        results = trainer.run_training(
            splits["train_feat"], splits["train_lbl"],
            splits["val_feat"], splits["val_lbl"],
            splits["test_feat"], splits["test_lbl"]
        )
        
        assert len(results) == 3  # utilization_profile, optimization_potential, performance_risk
        
        for target, paths in results.items():
            model_path = paths["model_path"]
            meta_path = paths["metadata_path"]
            
            assert os.path.exists(model_path)
            assert os.path.exists(meta_path)
            
            total_models_written += 1
            total_metadata_written += 1

            # Validate metadata companion details
            with open(meta_path, "r") as f:
                payload = json.load(f)
                assert payload["model_version"] == "2.0.0"
                assert payload["service_type"] == service
                assert payload["target_name"] == target
                assert payload["ordered_features"] == meta["features"]
                assert "evaluation_metrics" in payload
                assert "feature_importance" in payload
                
                # Check categorical encoding presence
                assert "categorical_encodings" in payload
                if meta["categorical"]:
                    for c in meta["categorical"]:
                        assert c in payload["categorical_encodings"]
                        assert len(payload["categorical_encodings"][c]) > 0
                
                # Check classification specific confusion matrix
                if target == "utilization_profile":
                    assert "confusion_matrix" in payload["evaluation_metrics"]
                    assert "classes_order" in payload["evaluation_metrics"]
                    
            print(f"  [OK] Target '{target}' trained, serialized, and metadata validated.")

    print(f"\nTotal models successfully generated: {total_models_written}")
    print(f"Total companion metadata files generated: {total_metadata_written}")
    assert total_models_written == 9
    assert total_metadata_written == 9
    print("[OK] Nine standalone model files and companion metadata JSONs verified.")

    # 5. Verify Training Failure Handling
    print("\n3. Testing Pipeline Failure Handling...")
    bad_trainer = ModelTrainer("ec2", services_data["ec2"]["features"], config)
    
    # Let's inject a NaN target value to force metrics/validation calculation failure
    bad_labels_path = os.path.join(temp_dir, "labels_ec2_train_bad.csv")
    bad_lbl_df = pd.read_csv(mock_paths["ec2"]["train_lbl"])
    bad_lbl_df.loc[0, "optimization_potential"] = float("nan")
    bad_lbl_df.to_csv(bad_labels_path, index=False)

    try:
        bad_trainer.run_training(
            mock_paths["ec2"]["train_feat"], bad_labels_path,
            mock_paths["ec2"]["val_feat"], mock_paths["ec2"]["val_lbl"],
            mock_paths["ec2"]["test_feat"], mock_paths["ec2"]["test_lbl"]
        )
        raise AssertionError("The training pipeline should have failed due to target NaN values.")
    except ModelTrainingError as e:
        print(f"[OK] Training failure correctly raised ModelTrainingError: {str(e)}")

    # 6. Clean up temporary files
    if os.path.exists(temp_dir):
        shutil.rmtree(temp_dir, ignore_errors=True)
    if os.path.exists(config.output_location):
        shutil.rmtree(config.output_location, ignore_errors=True)

    print("\n=== Verification Successful! All model training checks passed. ===")

if __name__ == "__main__":
    run_training_verification()
