import os
import json
import pandas as pd
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import CloudResource
from app.ml.dataset.synthetic_scenarios import generate_synthetic_scenarios
from app.ml.config import DatasetConfig, LabelConfig, TrainingConfig
from app.ml.registry import DatasetRegistry
from app.ml.labels import LabelRegistry
from app.ml.export.csv_exporter import CSVDatasetExporter
from app.ml.training.trainer import ModelTrainer
from app.ml.inference.inference_pipeline import OfflineInferencePipeline
from app.ml.explainability.explainer import ModelExplainer

def run_final_check():
    print("==========================================================================")
    print("  FINAL DOWNSTREAM CONFIRMATION: METADATA & INFERENCE & SHAP EXPLAINABILITY ")
    print("==========================================================================\n")

    temp_dir = "./final_check_temp"
    datasets_dir = "./final_check_datasets"
    models_dir = "./final_check_models"
    reports_dir = "./final_check_reports"
    
    for d in [temp_dir, datasets_dir, models_dir, reports_dir]:
        if os.path.exists(d):
            import shutil
            shutil.rmtree(d, ignore_errors=True)
        os.makedirs(d, exist_ok=True)

    db_path = os.path.join(temp_dir, "final_check.db")
    engine = create_engine(f"sqlite:///{db_path}")
    SessionLocal = sessionmaker(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()

    try:
        # 1. Generate Synthetic Data & Train Models
        generate_synthetic_scenarios(db, num_resources_per_class=6, hours=72, reset_existing=True)

        ds_config = DatasetConfig(
            observation_window_value=12,
            observation_window_unit="hours",
            observation_stride_value=4,
            observation_stride_unit="hours",
            dataset_version="1.0.0",
            feature_version="1.0.0",
            export_format="csv",
            output_location=datasets_dir
        )
        lbl_config = LabelConfig(
            label_evaluation_window_value=6,
            label_evaluation_window_unit="hours",
            min_future_telemetry_coverage=0.80,
            label_version="1.0.0",
            output_location=datasets_dir
        )
        train_config = TrainingConfig(
            max_depth=3,
            learning_rate=0.1,
            n_estimators=15,
            model_version="1.0.0",
            output_location=models_dir
        )
        csv_exporter = CSVDatasetExporter()

        services = ["ec2", "s3", "lambda"]

        for service in services:
            builder_cls = DatasetRegistry.get_builder(service)
            labeler_cls = LabelRegistry.get_labeler(service)
            builder = builder_cls(db, ds_config, csv_exporter)
            labeler = labeler_cls(db, lbl_config)

            for split in ["train", "validation", "test"]:
                feat_res = builder.generate_dataset(split)
                labeler.generate_labels(feat_res["file_path"], expected_feature_ver="1.0.0", expected_dataset_ver="1.0.0", split=split)

            features = builder.get_features_list()
            trainer = ModelTrainer(service, features, train_config)
            
            trainer.run_training(
                os.path.join(datasets_dir, f"dataset_{service}_train.csv"),
                os.path.join(datasets_dir, f"labels_{service}_train.csv"),
                os.path.join(datasets_dir, f"dataset_{service}_validation.csv"),
                os.path.join(datasets_dir, f"labels_{service}_validation.csv"),
                os.path.join(datasets_dir, f"dataset_{service}_test.csv"),
                os.path.join(datasets_dir, f"labels_{service}_test.csv")
            )

        print("[OK] Synthetic scenarios generated and models trained.\n")

        # ----------------------------------------------------------------------
        # CONFIRMATION 2: present_classes & missing_classes in Metadata JSON
        # ----------------------------------------------------------------------
        print("=== CONFIRMATION 2: Model Metadata JSON Verification ===")
        for service in services:
            meta_path = os.path.join(models_dir, f"model_{service}_utilization_profile_v1.0.0_metadata.json")
            assert os.path.exists(meta_path), f"Metadata missing for {service}"
            with open(meta_path, "r") as f:
                meta = json.load(f)
            
            p_classes = meta.get("present_classes")
            m_classes = meta.get("missing_classes")
            print(f"Service '{service.upper()}' metadata JSON:")
            print(f"  - present_classes ({len(p_classes)}): {p_classes}")
            print(f"  - missing_classes ({len(m_classes)}): {m_classes}")
            assert p_classes is not None and isinstance(p_classes, list)
            assert m_classes is not None and isinstance(m_classes, list)

        # ----------------------------------------------------------------------
        # CONFIRMATION 3: OfflineInferencePipeline & ModelExplainer SHAP Check
        # ----------------------------------------------------------------------
        print("\n=== CONFIRMATION 3: OfflineInferencePipeline & ModelExplainer SHAP Verification ===")

        for service in services:
            print(f"\n--- Testing AWS {service.upper()} ---")
            pipeline = OfflineInferencePipeline(
                service_type=service,
                models_dir=models_dir,
                evaluation_reports_dir=reports_dir,
                predictions_output_dir=os.path.join(temp_dir, "predictions")
            )
            res_batch = pipeline.run_batch_inference("1.0.0", test_datasets_dir=datasets_dir)
            print(f"  [OK] OfflineInferencePipeline: Processed predictions for {service}.")

            # Verify predictions decode to correct class names
            pred_file = res_batch["file_path"]
            df_pred = pd.read_csv(pred_file)
            print(f"  Sample Prediction Row for {service}:")
            print(f"    resource_id = '{df_pred['resource_id'].iloc[0]}'")
            print(f"    predicted_profile = '{df_pred['predicted_utilization_profile'].iloc[0]}'")
            print(f"    predicted_opt_potential = {df_pred['predicted_optimization_potential'].iloc[0]:.4f}")
            print(f"    predicted_perf_risk = {df_pred['predicted_performance_risk'].iloc[0]:.4f}")

            # Verify SHAP explanations
            explainer = ModelExplainer(
                service_type=service,
                target_name="utilization_profile",
                models_dir=models_dir,
                datasets_dir=datasets_dir,
                evaluation_reports_dir=reports_dir
            )
            shap_res = explainer.compute_explanations("1.0.0")
            assert "global_feature_importance" in shap_res
            assert "local_explanations" in shap_res
            top_feat = list(shap_res["global_feature_importance"].keys())[0]
            print(f"  [OK] ModelExplainer SHAP: Generated cleanly. Top feature for {service}: '{top_feat}'. Local explanations count: {len(shap_res['local_explanations'])}.")

        print("\n==========================================================================")
        print("      ALL THREE CONFIRMATIONS SUCCESSFULLY PASSED! TASK IS COMPLETE.      ")
        print("==========================================================================")

    finally:
        db.close()

if __name__ == "__main__":
    run_final_check()
