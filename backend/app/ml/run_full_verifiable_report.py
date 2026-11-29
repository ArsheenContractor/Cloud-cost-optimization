import os
import json
import random
import numpy as np
import pandas as pd
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import CloudResource, ProcessedMetric, TelemetryMetric
from app.ml.dataset.synthetic_scenarios import generate_synthetic_scenarios
from app.ml.config import DatasetConfig, LabelConfig, TrainingConfig
from app.ml.registry import DatasetRegistry
from app.ml.labels import LabelRegistry
from app.ml.export.csv_exporter import CSVDatasetExporter
from app.ml.training.trainer import ModelTrainer

def run_verifiable_report():
    print("==========================================================================")
    print("      VERIFIABLE PIPELINE REPORT: STRATIFIED SPLITS, SEEDING & METRICS     ")
    print("==========================================================================\n")
    random.seed(42)
    np.random.seed(42)

    temp_dir = "./verifiable_report_temp"
    datasets_dir = "./verifiable_report_datasets"
    models_dir = "./verifiable_report_models"
    
    for d in [temp_dir, datasets_dir, models_dir]:
        if os.path.exists(d):
            import shutil
            shutil.rmtree(d, ignore_errors=True)
        os.makedirs(d, exist_ok=True)

    db_path = os.path.join(temp_dir, "verifiable.db")
    engine = create_engine(f"sqlite:///{db_path}")
    SessionLocal = sessionmaker(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()

    try:
        # 1. Generate Synthetic Scenarios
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
        split_paths = {}

        print("\n==========================================================================")
        print("  1. RESOURCE-TO-SPLIT STRATIFIED ASSIGNMENTS                             ")
        print("==========================================================================")

        for service in services:
            print(f"\n--- Service: AWS {service.upper()} ---")
            builder_cls = DatasetRegistry.get_builder(service)
            labeler_cls = LabelRegistry.get_labeler(service)
            builder = builder_cls(db, ds_config, csv_exporter)
            labeler = labeler_cls(db, lbl_config)

            split_paths[service] = {}
            assignments = []
            
            for split in ["train", "validation", "test"]:
                feat_res = builder.generate_dataset(split)
                lbl_res = labeler.generate_labels(feat_res["file_path"], expected_feature_ver="1.0.0", expected_dataset_ver="1.0.0", split=split)
                split_paths[service][f"{split}_feat"] = feat_res["file_path"]
                split_paths[service][f"{split}_lbl"] = lbl_res["file_path"]

                df_feat = pd.read_csv(feat_res["file_path"])
                df_lbl = pd.read_csv(lbl_res["file_path"])
                
                res_in_split = sorted(df_feat["resource_id"].unique())
                for r_id in res_in_split:
                    res_obj = db.query(CloudResource).filter(CloudResource.resource_id == r_id).first()
                    prof_tag = res_obj.tags.get("ProfileTarget", "unknown") if res_obj and res_obj.tags else "unknown"
                    assignments.append({"resource_id": r_id, "profile_target": prof_tag, "split": split})

            df_assign = pd.DataFrame(assignments)
            print("Resource-to-Split Stratified Matrix:")
            pivot = pd.crosstab(df_assign["profile_target"], df_assign["split"])
            print(pivot)

        print("\n==========================================================================")
        print("  2. CORRELATION TABLES (RAW DATASET CALCULATIONS)                        ")
        print("==========================================================================")

        for service in services:
            print(f"\n--- Service: AWS {service.upper()} ---")
            df_feat = pd.read_csv(split_paths[service]["train_feat"])
            df_lbl = pd.read_csv(split_paths[service]["train_lbl"])
            merged = pd.merge(df_feat, df_lbl, on=["resource_id", "window_end_time"])

            num_cols = [c for c in df_feat.columns if c not in ["resource_id", "window_end_time"] and pd.api.types.is_numeric_dtype(df_feat[c])]
            
            for target in ["optimization_potential", "performance_risk"]:
                corrs = {}
                for col in num_cols:
                    s_feat = merged[col]
                    s_tgt = merged[target]
                    if s_feat.std() > 0 and s_tgt.std() > 0:
                        c_val = s_feat.corr(s_tgt)
                        corrs[col] = c_val
                    else:
                        corrs[col] = 0.0
                
                sorted_corrs = sorted(corrs.items(), key=lambda x: abs(x[1]), reverse=True)
                print(f"\nCorrelation Table for Target '{target}':")
                for feat, c_val in sorted_corrs[:6]:
                    print(f"  - {feat:<32}: Pearson Correlation = {c_val:+.4f}")

        print("\n==========================================================================")
        print("  3. TRAIN / TEST RESOURCE ID DISJOINTNESS PROOF                          ")
        print("==========================================================================")
        for service in services:
            df_tr = pd.read_csv(split_paths[service]["train_feat"])
            df_val = pd.read_csv(split_paths[service]["validation_feat"])
            df_te = pd.read_csv(split_paths[service]["test_feat"])

            tr_ids = set(df_tr["resource_id"].unique())
            val_ids = set(df_val["resource_id"].unique())
            te_ids = set(df_te["resource_id"].unique())

            overlap = tr_ids.intersection(te_ids)
            print(f"AWS {service.upper()}: Train Resources ({len(tr_ids)}), Val Resources ({len(val_ids)}), Test Resources ({len(te_ids)}). Overlap: {len(overlap)} (IDs: {overlap})")

        print("\n==========================================================================")
        print("  4. RAW MODEL EVALUATION METRICS & CONFUSION MATRICES FOR ALL 9 MODELS    ")
        print("==========================================================================")

        for service in services:
            print(f"\n======================================================================")
            print(f"                   AWS {service.upper()} MODEL RESULTS                ")
            print(f"======================================================================")
            
            features = DatasetRegistry.get_builder(service)(db, ds_config, csv_exporter).get_features_list()
            trainer = ModelTrainer(service, features, train_config)
            
            splits = split_paths[service]
            results = trainer.run_training(
                splits["train_feat"], splits["train_lbl"],
                splits["validation_feat"], splits["validation_lbl"],
                splits["test_feat"], splits["test_lbl"]
            )

            for target in ["utilization_profile", "optimization_potential", "performance_risk"]:
                meta_path = results[target]["metadata_path"]
                with open(meta_path, "r") as f:
                    meta = json.load(f)

                print(f"\n--- Target: '{target}' ---")
                metrics = meta["evaluation_metrics"]
                for k, v in metrics.items():
                    if k == "confusion_matrix":
                        print("  Confusion Matrix:")
                        cm = np.array(v)
                        print(cm)
                    else:
                        print(f"  - {k}: {v}")

    finally:
        db.close()

if __name__ == "__main__":
    run_verifiable_report()
