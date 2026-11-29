import os
import shutil
import pandas as pd
from app.database import SessionLocal
from app.ml.config import DatasetConfig, LabelConfig, TrainingConfig
from app.ml.registry import DatasetRegistry
from app.ml.labels import LabelRegistry
from app.ml.export.csv_exporter import CSVDatasetExporter
from app.ml.training.trainer import ModelTrainer
from app.ml.dataset.synthetic_scenarios import generate_synthetic_scenarios

def train_production_models():
    print("=== Retraining Production ML Models on Clean Datasets ===")
    
    # 1. Clear/Create Output Directories
    models_dir = "./models"
    datasets_dir = "./datasets"
    
    if os.path.exists(models_dir):
        shutil.rmtree(models_dir, ignore_errors=True)
    os.makedirs(models_dir, exist_ok=True)
    os.makedirs(datasets_dir, exist_ok=True)
    print(f"[OK] Cleared models output directory: {models_dir}")

    db = SessionLocal()
    try:
        # Generate stochastic synthetic workload scenarios in the production DB
        print("\n=== Populating Database with Synthetic Telemetry Scenarios ===")
        gen_result = generate_synthetic_scenarios(db, num_resources_per_class=6, hours=72, reset_existing=True)
        assert gen_result["status"] == "success"
        print(f"[OK] Telemetry scenarios populated: {gen_result['total_resources']} resources, {gen_result['total_telemetry']} metrics.")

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

        services = ["ec2", "s3", "lambda"]
        csv_exporter = CSVDatasetExporter()
        
        split_paths = {}

        for service in services:
            print(f"\nGenerating datasets for AWS {service.upper()}...")
            builder_cls = DatasetRegistry.get_builder(service)
            labeler_cls = LabelRegistry.get_labeler(service)
            
            builder = builder_cls(db, ds_config, csv_exporter, label_config=lbl_config)
            labeler = labeler_cls(db, lbl_config)
            
            split_paths[service] = {}

            for split in ["train", "validation", "test"]:
                # Build feature dataset
                feat_res = builder.generate_dataset(split)
                feat_path = feat_res["file_path"]
                split_paths[service][f"{split}_feat"] = feat_path

                # Generate target labels
                lbl_res = labeler.generate_labels(feat_path, expected_feature_ver="1.0.0", expected_dataset_ver="1.0.0", split=split)
                lbl_path = lbl_res["file_path"]
                split_paths[service][f"{split}_lbl"] = lbl_path
                print(f"  - Split '{split}': {feat_res['row_count']} feature rows -> {lbl_res['labeled_samples']} labeled samples.")

        # 2. Train Models
        print("\n=== Starting Model Training ===")
        train_config = TrainingConfig(
            max_depth=3,
            learning_rate=0.1,
            n_estimators=50,
            model_version="1.0.0",
            output_location=models_dir
        )

        for service in services:
            print(f"\n--- Training Models for AWS {service.upper()} ---")
            features = DatasetRegistry.get_builder(service)(db, ds_config, csv_exporter, label_config=lbl_config).get_features_list()
            trainer = ModelTrainer(service, features, train_config)
            
            splits = split_paths[service]
            trainer.run_training(
                splits["train_feat"], splits["train_lbl"],
                splits["validation_feat"], splits["validation_lbl"],
                splits["test_feat"], splits["test_lbl"]
            )
            print(f"[OK] Training and metadata generation complete for {service.upper()}.")

        print("\n=== Retraining Production ML Models Succeeded! ===")
    finally:
        db.close()

if __name__ == "__main__":
    train_production_models()
