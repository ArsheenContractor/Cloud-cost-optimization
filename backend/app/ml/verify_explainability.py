import os
import shutil
import json
import numpy as np
import pandas as pd
from app.ml.config import TrainingConfig
from app.ml.training.trainer import ModelTrainer
from app.ml.explainability.explainer import ModelExplainer, ModelExplainabilityError
from app.ml.explainability.reporter import ExplanationReporter

def run_explainability_verification():
    print("=== Sprint 8B.7: Model Explainability Pipeline Verification ===")
    
    # 1. Setup folders
    temp_dir = "./verification_explain_temp"
    models_dir = "./verification_explain_models"
    eval_reports_dir = "./verification_explain_eval_reports"
    explain_reports_dir = "./verification_explain_reports"
    
    for d in [temp_dir, models_dir, eval_reports_dir, explain_reports_dir]:
        if os.path.exists(d):
            shutil.rmtree(d, ignore_errors=True)
        os.makedirs(d, exist_ok=True)

    # 2. Setup Config
    train_config = TrainingConfig(
        max_depth=3,
        learning_rate=0.1,
        n_estimators=10,
        model_version="4.0.0",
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
            n_rows = 15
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

            lbl_rows = []
            utilization_profiles = ["Inactive", "Low_Utility", "Steady", "Bursty", "Cyclic"]
            for i in range(n_rows):
                lbl_rows.append({
                    "resource_id": f"res-{service}-{i}",
                    "window_end_time": "2026-07-15T00:00:00+00:00",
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
                        "mean_absolute_error": 0.045,
                        "root_mean_squared_error": 0.065
                    }
                }
            }
            with open(report_path, "w") as f:
                json.dump(report_data, f, indent=2)

    # 6. Instantiate Explainer and run explainability calculations
    print("\n4. Running Model Explainer and Verifying Outputs...")
    reporter = ExplanationReporter(explain_reports_dir)

    for service in services_data.keys():
        for target in targets:
            print(f"  Explaining {service} - {target}...")
            explainer = ModelExplainer(
                service_type=service,
                target_name=target,
                models_dir=models_dir,
                datasets_dir=temp_dir,
                evaluation_reports_dir=eval_reports_dir
            )
            
            explanations = explainer.compute_explanations(train_config.model_version)
            
            # Export reports
            json_path, md_path = reporter.export_reports(explanations)
            assert os.path.exists(json_path)
            assert os.path.exists(md_path)
            
            # 7. Assertions on explainability output
            # Check global importance keys matches features list
            global_imp = explanations["global_feature_importance"]
            expected_feats = services_data[service]["features"]
            assert set(global_imp.keys()) == set(expected_feats)
            
            # Check local explanations
            local_exps = explanations["local_explanations"]
            assert len(local_exps) == 15
            
            # Pick a sample row and assert mathematical consistency
            sample = local_exps[0]
            assert "base_value" in sample
            assert "prediction_info" in sample
            assert "top_positive_contributors" in sample
            assert "top_negative_contributors" in sample
            
            # Check feature triplets association (feature_name, actual_value, contribution)
            for item in sample["top_positive_contributors"] + sample["top_negative_contributors"]:
                assert "feature_name" in item
                assert "actual_value" in item
                assert "shap_contribution" in item

            if target == "utilization_profile":
                pred_info = sample["prediction_info"]
                assert "predicted_class_name" in pred_info
                # Assert classifier confidence score (probability) exists
                assert "confidence_score" in pred_info
                # Assert no regression metrics references in classifier prediction info
                assert "evaluation_reference" not in pred_info
                
                # Verify reconstructed prediction sum
                total_shap = sum(c["shap_contribution"] for c in sample["all_contributions"])
                assert abs((sample["base_value"] + total_shap) - pred_info["reconstructed_prediction_margin"]) < 1e-4
            else:
                pred_info = sample["prediction_info"]
                assert "predicted_value" in pred_info
                # Assert regression reports evaluation reference metrics (MAE/RMSE)
                assert "evaluation_reference" in pred_info
                assert pred_info["evaluation_reference"]["mae"] == 0.045
                assert pred_info["evaluation_reference"]["rmse"] == 0.065
                # Assert no classification confidence score exists
                assert "confidence_score" not in pred_info
                
                # Verify reconstructed prediction sum
                total_shap = sum(c["shap_contribution"] for c in sample["all_contributions"])
                assert abs((sample["base_value"] + total_shap) - pred_info["reconstructed_prediction"]) < 1e-4

            print(f"    [OK] Global and local SHAP mathematical consistency verified.")

    # 8. Clean up
    for d in [temp_dir, models_dir, eval_reports_dir]:
        if os.path.exists(d):
            shutil.rmtree(d, ignore_errors=True)

    print("\n=== Verification Successful! All model explainability checks passed. ===")

if __name__ == "__main__":
    run_explainability_verification()
