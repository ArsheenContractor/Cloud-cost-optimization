import os
import shutil
import json
import pandas as pd
from datetime import datetime, timezone
from app.database import SessionLocal
from app.ml.config import TrainingConfig, EvaluationConfig
from app.ml.training.trainer import ModelTrainer
from app.ml.evaluation.evaluator_pipeline import ModelEvaluatorPipeline, ModelEvaluationError
from app.ml.evaluation.reporter import EvaluationReporter

def run_evaluation_verification():
    print("=== Sprint 8B.6: Model Evaluation Pipeline Verification ===")
    
    # 1. Setup folders
    temp_dir = "./verification_eval_temp"
    models_dir = "./verification_eval_models"
    reports_dir = "./verification_eval_reports"
    
    for d in [temp_dir, models_dir, reports_dir]:
        if os.path.exists(d):
            shutil.rmtree(d)
        os.makedirs(d, exist_ok=True)

    # 2. Setup Configs
    train_config = TrainingConfig(
        max_depth=3,
        learning_rate=0.1,
        n_estimators=10,
        model_version="3.0.0",
        output_location=models_dir
    )

    eval_config = EvaluationConfig(
        min_accuracy=0.70,
        min_f1_macro=0.65,
        max_rmse=0.25,
        max_mae=0.20,
        min_r2=0.30,
        max_overfit_gap_pct=0.15,
        models_location=models_dir,
        datasets_location=temp_dir,
        output_location=reports_dir
    )

    # 3. Create Mock Train/Val/Test Splits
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
            # Generate 20 rows for train, 15 for val, 15 for test
            n_rows = 20 if split == "train" else 15
            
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
                        # For test split, let's inject high variance to trigger overfitting warn!
                        if split == "test":
                            row[col] = 100.0 + i * 10.0  # high variance shift
                        else:
                            row[col] = 10.0 + i
                feat_rows.append(row)

            # Create labels matrix
            lbl_rows = []
            utilization_profiles = ["Inactive", "Low_Utility", "Steady", "Bursty", "Cyclic"]
            for i in range(n_rows):
                # For classification target classes:
                # Train/val cycle through all classes.
                # If we test ROC-AUC single-class fallback, we can use a separate check later.
                lbl_rows.append({
                    "resource_id": f"res-{service}-{i}",
                    "window_end_time": "2026-07-15T00:00:00+00:00",
                    "utilization_profile": utilization_profiles[i % 5] if split != "test" else "Steady", # Test set has only Steady!
                    "optimization_potential": 0.50 if split != "test" else 0.95,
                    "performance_risk": 0.10 if split != "test" else 0.90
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
    print("[OK] All 9 models trained and serialized.")

    # 5. Evaluate all models
    print("\n3. Evaluating Models and Checking Threshold Audits...")
    
    reporter = EvaluationReporter(reports_dir)
    summary_statuses = {}

    targets = ["utilization_profile", "optimization_potential", "performance_risk"]
    
    for service, meta in services_data.items():
        summary_statuses[service] = {}
        for target in targets:
            print(f"  Evaluating {service} - {target}...")
            pipeline = ModelEvaluatorPipeline(service, target, eval_config)
            
            # Run evaluation
            results = pipeline.evaluate_model(train_config.model_version)
            
            # Export reports
            json_path, md_path = reporter.export_reports(results)
            assert os.path.exists(json_path)
            assert os.path.exists(md_path)
            
            # Check conditional ROC-AUC set to N/A
            if target == "utilization_profile":
                # In test split, all rows were mapped to "Steady" (single-class test).
                # Therefore, ROC-AUC must fallback to "N/A"!
                roc_auc = results["metrics"]["test"]["roc_auc"]
                assert roc_auc == "N/A"
                print("    [OK] Conditional ROC-AUC verified (correctly fell back to 'N/A' on single-class split).")

            # Check Overfitting gap warning triggered
            # The test features had a major value shift (shifted by 100.0), so test performance is poor,
            # triggering overfitting gaps. Let's verify status is PASS_WITH_WARNINGS or FAIL.
            status = results["readiness_status"]
            assert status in ["PASS_WITH_WARNINGS", "FAIL"]
            
            if status == "PASS_WITH_WARNINGS":
                # Ensure the warnings logged references the overfit gap
                overfit_warnings = [w for w in results["warnings"] if "Overfitting Warning" in w]
                assert len(overfit_warnings) > 0
                print(f"    [OK] Config-driven Overfitting warning triggered: {overfit_warnings[0]}")
            elif status == "FAIL":
                print(f"    [OK] Model successfully marked as FAIL due to poor test set performance: {results['failures']}")
                
            summary_statuses[service][target] = {
                "readiness_status": status,
                "metrics_test": results["metrics"]["test"]
            }

    # 6. Export consolidated summary
    print("\n4. Exporting Consolidated Evaluation Summary...")
    summary_path = reporter.export_summary(summary_statuses)
    assert os.path.exists(summary_path)
    
    with open(summary_path, "r") as f:
        summary_obj = json.load(f)
        assert len(summary_obj) == 3
        print(json.dumps(summary_obj, indent=2))
        
    print("[OK] Consolidated summary JSON verified.")

    # 7. Clean up temporary files
    for d in [temp_dir, models_dir, reports_dir]:
        if os.path.exists(d):
            shutil.rmtree(d, ignore_errors=True)

    print("\n=== Verification Successful! All model evaluation checks passed. ===")

if __name__ == "__main__":
    run_evaluation_verification()
