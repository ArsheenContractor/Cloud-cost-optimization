import os
import shutil
import json
import pandas as pd
from app.ml.config import TrainingConfig
from app.ml.training.trainer import ModelTrainer
from app.ml.inference.inference_pipeline import OfflineInferencePipeline, InferenceValidationError
from app.ml.inference.schemas import ServiceBatchInferenceResult

def run_inference_verification():
    print("=== Sprint 8B.8: Offline Inference Pipeline Verification ===")
    
    # 1. Setup folders
    temp_dir = "./verification_inf_temp"
    models_dir = "./verification_inf_models"
    eval_reports_dir = "./verification_inf_eval_reports"
    predictions_dir = "./verification_inf_predictions"
    
    for d in [temp_dir, models_dir, eval_reports_dir, predictions_dir]:
        if os.path.exists(d):
            shutil.rmtree(d, ignore_errors=True)
        os.makedirs(d, exist_ok=True)

    # 2. Setup Config
    train_config = TrainingConfig(
        max_depth=3,
        learning_rate=0.1,
        n_estimators=10,
        model_version="5.0.0",
        output_location=models_dir
    )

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

    # 3. Create Mock Dataset splits
    print("\n1. Writing Dataset Splits for All Services...")
    for service, meta in services_data.items():
        mock_paths[service] = {}
        features = meta["features"]
        cat_cols = meta["categorical"]

        for split in ["train", "val", "test"]:
            n_rows = 10
            feat_rows = []
            for i in range(n_rows):
                row = {
                    "resource_id": f"res-{service}-{i}",
                    "window_end_time": f"2026-07-15T{i:02d}:00:00+00:00"
                }
                for col in features:
                    if col in cat_cols:
                        row[col] = "us-east-1" if i % 2 == 0 else "us-west-2"
                    else:
                        row[col] = 10.0 + i
                feat_rows.append(row)

            lbl_rows = []
            utilization_profiles = ["Inactive", "Low_Utility", "Steady", "Bursty", "Cyclic"]
            for i in range(n_rows):
                lbl_rows.append({
                    "resource_id": f"res-{service}-{i}",
                    "window_end_time": f"2026-07-15T{i:02d}:00:00+00:00",
                    "utilization_profile": utilization_profiles[i % 5],
                    "optimization_potential": 0.40 + (i * 0.03),
                    "performance_risk": 0.05 + (i * 0.02)
                })

            feat_df = pd.DataFrame(feat_rows)
            lbl_df = pd.DataFrame(lbl_rows)

            feat_csv_path = os.path.join(temp_dir, f"dataset_{service}_{split}.csv")
            lbl_csv_path = os.path.join(temp_dir, f"labels_{service}_{split}.csv")
            
            feat_df.to_csv(feat_csv_path, index=False)
            lbl_df.to_csv(lbl_csv_path, index=False)

            mock_paths[service][f"{split}_feat"] = feat_csv_path
            mock_paths[service][f"{split}_lbl"] = lbl_csv_path

    # 4. Train temporary models (Sprint 8B.5 logic)
    print("\n2. Training Temporary Models using ModelTrainer...")
    for service, meta in services_data.items():
        trainer = ModelTrainer(service, meta["features"], train_config)
        splits = mock_paths[service]
        trainer.run_training(
            splits["train_feat"], splits["train_lbl"],
            splits["val_feat"], splits["val_lbl"],
            splits["test_feat"], splits["test_lbl"]
        )

    # 5. Create Mock Evaluation Reports JSON files (Sprint 8B.6 evaluation outputs)
    print("\n3. Writing Mock Evaluation Reports JSON Files...")
    targets = ["utilization_profile", "optimization_potential", "performance_risk"]
    for service in services_data.keys():
        for target in targets:
            report_name = f"evaluation_{service}_{target}.json"
            report_path = os.path.join(eval_reports_dir, report_name)
            report_data = {
                "service_type": service,
                "target_name": target,
                "metrics": {
                    "test": {
                        "mean_absolute_error": 0.035,
                        "root_mean_squared_error": 0.055
                    }
                }
            }
            with open(report_path, "w") as f:
                json.dump(report_data, f, indent=2)

    # 6. Instantiate Offline Inference Pipeline and run predictions
    print("\n4. Running Batch Offline Inference and Verifying Outputs...")
    
    for service, meta in services_data.items():
        print(f"  Running batch inference for AWS {service.upper()}...")
        pipeline = OfflineInferencePipeline(
            service_type=service,
            models_dir=models_dir,
            evaluation_reports_dir=eval_reports_dir,
            predictions_output_dir=predictions_dir
        )
        
        # Load test feature dataset
        test_feat_path = mock_paths[service]["test_feat"]
        df_test = pd.read_csv(test_feat_path)
        
        # Run inference
        batch_result = pipeline.run_batch_inference(df_test, train_config.model_version)
        assert isinstance(batch_result, ServiceBatchInferenceResult)
        
        # A. Assert Row Order Preservation
        assert len(batch_result.predictions) == len(df_test)
        for i in range(len(df_test)):
            pred = batch_result.predictions[i]
            orig_row = df_test.iloc[i]
            assert pred.resource_id == orig_row["resource_id"]
            assert pred.window_end_time == orig_row["window_end_time"]
            
        print("    [OK] Row order and original identifiers (resource_id, window_end_time) verified.")
        
        # B. Assert Model Provenance
        for pred in batch_result.predictions:
            assert "utilization_profile" in pred.model_provenance
            assert "optimization_potential" in pred.model_provenance
            assert "performance_risk" in pred.model_provenance
            
            assert pred.model_provenance["utilization_profile"]["model_version"] == train_config.model_version
            assert pred.model_provenance["utilization_profile"]["model_file"] == f"model_{service}_utilization_profile_{train_config.model_version}.json"
            
        print("    [OK] Strict model provenance mappings verified.")

        # C. Assert Summary Details
        summary = batch_result.summary
        assert summary.total_rows_processed == 10
        assert summary.successful_predictions == 10
        assert summary.rows_with_warnings == 0
        assert summary.failed_rows == 0
        print("    [OK] Batch summary statistics verified.")

        # D. Assert Unseen Encodings Behavior (Warnings)
        if service == "s3":
            # Add an unseen region string to test warnings mapping
            df_test_unseen = df_test.copy()
            df_test_unseen.loc[2, "region"] = "eu-central-1"  # Unseen region!
            
            batch_result_unseen = pipeline.run_batch_inference(df_test_unseen, train_config.model_version)
            
            # Row index 2 should have warnings mapping to unseen value
            row_warnings = batch_result_unseen.predictions[2].warnings
            assert len(row_warnings) == 1
            assert "Unseen category value 'eu-central-1'" in row_warnings[0]
            
            # Verify batch summary updated the warning count
            assert batch_result_unseen.summary.rows_with_warnings == 1
            print("    [OK] Unseen category value mapping to -1.0 with warnings verified.")

    # 7. Test Compatibility Verification Failure Handling
    print("\n5. Testing Model Compatibility Verification Failure Handling...")
    # Intentionally corrupt one metadata file's ordered features list
    corrupted_metadata_path = os.path.join(models_dir, f"model_ec2_performance_risk_{train_config.model_version}_metadata.json")
    with open(corrupted_metadata_path, "r") as f:
        meta_corrupt = json.load(f)
    
    meta_corrupt["ordered_features"].append("dummy_feature_field")
    with open(corrupted_metadata_path, "w") as f:
        json.dump(meta_corrupt, f, indent=2)

    # Re-run EC2 inference, expecting compatibility verification to throw error
    pipeline_fail = OfflineInferencePipeline(
        service_type="ec2",
        models_dir=models_dir,
        evaluation_reports_dir=eval_reports_dir,
        predictions_output_dir=predictions_dir
    )
    
    df_test_ec2 = pd.read_csv(mock_paths["ec2"]["test_feat"])
    try:
        pipeline_fail.run_batch_inference(df_test_ec2, train_config.model_version)
        raise AssertionError("Inference compatibility check should have failed but did not.")
    except InferenceValidationError as e:
        print(f"  [OK] Model compatibility validation correctly raised error: {str(e)}")

    # 8. Clean up
    for d in [temp_dir, models_dir, eval_reports_dir, predictions_dir]:
        if os.path.exists(d):
            shutil.rmtree(d, ignore_errors=True)

    print("\n=== Verification Successful! All inference pipeline checks passed. ===")

if __name__ == "__main__":
    run_inference_verification()
