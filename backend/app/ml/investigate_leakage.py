import os
import json
import pandas as pd
import numpy as np
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.services.pricing import S3_STANDARD_GB_RATE, S3_GLACIER_GB_RATE
from app.models import CloudResource, ProcessedMetric, TelemetryMetric
from app.ml.dataset.synthetic_scenarios import generate_synthetic_scenarios
from app.ml.config import DatasetConfig, LabelConfig, TrainingConfig
from app.ml.registry import DatasetRegistry
from app.ml.labels import LabelRegistry
from app.ml.export.csv_exporter import CSVDatasetExporter
from app.ml.training.trainer import ModelTrainer

def run_investigation():
    print("==========================================================================")
    print("  ROOT CAUSE INVESTIGATION: LEAKAGE, DISJOINTNESS, AND SYNTHETIC DIVERSITY")
    print("==========================================================================\n")

    temp_dir = "./investigation_temp"
    datasets_dir = "./investigation_datasets"
    labels_dir = "./investigation_labels"
    models_dir = "./investigation_models"
    
    for d in [temp_dir, datasets_dir, labels_dir, models_dir]:
        if os.path.exists(d):
            import shutil
            shutil.rmtree(d, ignore_errors=True)
        os.makedirs(d, exist_ok=True)

    db_path = os.path.join(temp_dir, "investigation.db")
    engine = create_engine(f"sqlite:///{db_path}")
    SessionLocal = sessionmaker(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()

    try:
        # 1. Generate Synthetic Data
        print("1. Generating Synthetic Data...")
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
        csv_exporter = CSVDatasetExporter()

        services = ["ec2", "s3", "lambda"]
        data_by_service = {}

        for service in services:
            builder_cls = DatasetRegistry.get_builder(service)
            labeler_cls = LabelRegistry.get_labeler(service)
            builder = builder_cls(db, ds_config, csv_exporter)
            labeler = labeler_cls(db, lbl_config)

            data_by_service[service] = {}
            for split in ["train", "validation", "test"]:
                feat_res = builder.generate_dataset(split)
                lbl_res = labeler.generate_labels(feat_res["file_path"], expected_feature_ver="1.0.0", expected_dataset_ver="1.0.0", split=split)
                
                df_feat = pd.read_csv(feat_res["file_path"])
                df_lbl = pd.read_csv(lbl_res["file_path"])
                merged = pd.merge(df_feat, df_lbl, on=["resource_id", "window_end_time"])
                data_by_service[service][split] = merged

        print("[OK] Datasets generated for investigation.\n")

        # ----------------------------------------------------------------------
        # INVESTIGATION ITEM 1: Label-to-Feature Leakage
        # ----------------------------------------------------------------------
        print("==========================================================================")
        print("  INVESTIGATION ITEM 1: LABEL-TO-FEATURE CORRELATION & LEAKAGE CHECK    ")
        print("==========================================================================")

        for service in services:
            print(f"\n--- Service: AWS {service.upper()} ---")
            df_train = data_by_service[service]["train"]
            builder = DatasetRegistry.get_builder(service)(db, ds_config, csv_exporter)
            feature_cols = [c for c in builder.get_features_list() if c in df_train.columns and pd.api.types.is_numeric_dtype(df_train[c])]

            for target in ["optimization_potential", "performance_risk"]:
                if target not in df_train.columns:
                    continue
                target_series = df_train[target]
                correlations = {}
                for col in feature_cols:
                    # Drop NaNs for correlation calculation
                    valid = df_train[[col, target]].dropna()
                    if len(valid) > 1 and valid[col].std() > 0 and valid[target].std() > 0:
                        corr = valid[col].corr(valid[target])
                        correlations[col] = corr
                    else:
                        correlations[col] = 0.0

                sorted_corrs = sorted(correlations.items(), key=lambda x: abs(x[1]), reverse=True)
                print(f"\nTop 5 Most Correlated Features with '{target}':")
                for feat, c_val in sorted_corrs[:5]:
                    print(f"  - {feat:<30}: Pearson correlation = {c_val:.4f}")

        # ----------------------------------------------------------------------
        # INVESTIGATION ITEM 2: Train/Test Resource Isolation & Synthetic Resource Diversity
        # ----------------------------------------------------------------------
        print("\n==========================================================================")
        print("  INVESTIGATION ITEM 2: TRAIN / TEST ISOLATION & SYNTHETIC DIVERSITY     ")
        print("==========================================================================")

        for service in services:
            df_tr = data_by_service[service]["train"]
            df_val = data_by_service[service]["validation"]
            df_te = data_by_service[service]["test"]

            tr_ids = set(df_tr["resource_id"].unique())
            val_ids = set(df_val["resource_id"].unique())
            te_ids = set(df_te["resource_id"].unique())

            overlap_tr_te = tr_ids.intersection(te_ids)
            overlap_tr_val = tr_ids.intersection(val_ids)

            print(f"\n--- Service: AWS {service.upper()} ---")
            print(f"Train Resource Count: {len(tr_ids)} | Validation: {len(val_ids)} | Test: {len(te_ids)}")
            print(f"Train vs Test Resource ID Overlap: {len(overlap_tr_te)} resources ({overlap_tr_te})")
            print(f"Train vs Val Resource ID Overlap:  {len(overlap_tr_val)} resources ({overlap_tr_val})")

        # ----------------------------------------------------------------------
        # INVESTIGATION ITEM 3: Explanation of Identical Predictions (0.9570)
        # ----------------------------------------------------------------------
        print("\n==========================================================================")
        print("  INVESTIGATION ITEM 3: EXPLAINING SAMPLE PREDICTION 0.9570 IN S3 & EC2  ")
        print("==========================================================================")
        
        # S3 Calculation
        standard_rate = S3_STANDARD_GB_RATE
        glacier_rate = S3_GLACIER_GB_RATE
        s3_calc = (standard_rate - glacier_rate) / standard_rate
        print(f"S3 Inactive Bucket Optimization Potential Formula:")
        print(f"  (S3_Standard - Glacier_Flexible_Retrieval) / S3_Standard = ({standard_rate} - {glacier_rate}) / {standard_rate} = {s3_calc:.6f} -> round to 4 decimals = {round(s3_calc, 4)}")

        # EC2 Calculation
        # Let's inspect EC2 inactive sample prediction
        print("\nEC2 Optimization Potential Formula for 'm5.large' -> 't3.micro':")
        p_curr = 0.0960  # m5.large
        p_target = 0.0104 # t3.micro
        ec2_calc_m5 = (p_curr - p_target) / p_curr
        print(f"  (m5.large price - t3.micro price) / m5.large price = ({p_curr} - {p_target}) / {p_curr} = {ec2_calc_m5:.6f} -> round to 4 decimals = {round(ec2_calc_m5, 4)}")

        p_curr_c6g = 0.1360
        ec2_calc_c6g = (p_curr_c6g - p_target) / p_curr_c6g
        print(f"  (c6g.xlarge price - t3.micro price) / c6g.xlarge price = ({p_curr_c6g} - {p_target}) / {p_curr_c6g} = {ec2_calc_c6g:.6f} -> round to 4 decimals = {round(ec2_calc_c6g, 4)}")

        # ----------------------------------------------------------------------
        # INVESTIGATION ITEM 4: Raw Telemetry Inspection Across Resources
        # ----------------------------------------------------------------------
        print("\n==========================================================================")
        print("  INVESTIGATION ITEM 4: HOUR-BY-HOUR RAW TELEMETRY INSPECTION           ")
        print("==========================================================================")

        res1_id = "synth-ec2-bursty-01"
        res2_id = "synth-ec2-bursty-02"

        r1_metrics = db.query(TelemetryMetric).filter(TelemetryMetric.resource_id == res1_id, TelemetryMetric.metric_name == "CPUUtilization").order_by(TelemetryMetric.timestamp.asc()).all()
        r2_metrics = db.query(TelemetryMetric).filter(TelemetryMetric.resource_id == res2_id, TelemetryMetric.metric_name == "CPUUtilization").order_by(TelemetryMetric.timestamp.asc()).all()

        print(f"\nFirst 12 Hours CPU Telemetry for '{res1_id}' vs '{res2_id}':")
        print(f"{'Hour':<6} | {'synth-ec2-bursty-01 CPU (%)':<28} | {'synth-ec2-bursty-02 CPU (%)':<28}")
        print("-" * 68)
        for h in range(min(12, len(r1_metrics), len(r2_metrics))):
            v1 = r1_metrics[h].metric_value
            v2 = r2_metrics[h].metric_value
            print(f"H+{h:02d}   | {v1:<28.2f} | {v2:<28.2f}")

    finally:
        db.close()

if __name__ == "__main__":
    run_investigation()
