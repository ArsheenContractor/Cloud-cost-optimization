import os
import json
import math
import pandas as pd
import numpy as np
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import CloudResource, ProcessedMetric, TelemetryMetric
from app.ml.dataset.synthetic_scenarios import generate_synthetic_scenarios
from app.ml.config import DatasetConfig, LabelConfig
from app.ml.registry import DatasetRegistry
from app.ml.labels import LabelRegistry
from app.ml.export.csv_exporter import CSVDatasetExporter

def run_detailed_report():
    temp_dir = "./detailed_report_temp"
    datasets_dir = "./detailed_report_datasets"
    
    for d in [temp_dir, datasets_dir]:
        if os.path.exists(d):
            import shutil
            shutil.rmtree(d, ignore_errors=True)
        os.makedirs(d, exist_ok=True)

    db_path = os.path.join(temp_dir, "report.db")
    engine = create_engine(f"sqlite:///{db_path}")
    SessionLocal = sessionmaker(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()

    try:
        # Generate synthetic data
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
        data = {}

        for service in services:
            builder_cls = DatasetRegistry.get_builder(service)
            labeler_cls = LabelRegistry.get_labeler(service)
            builder = builder_cls(db, ds_config, csv_exporter)
            labeler = labeler_cls(db, lbl_config)

            data[service] = {}
            for split in ["train", "validation", "test"]:
                feat_res = builder.generate_dataset(split)
                lbl_res = labeler.generate_labels(feat_res["file_path"], expected_feature_ver="1.0.0", expected_dataset_ver="1.0.0", split=split)
                
                df_feat = pd.read_csv(feat_res["file_path"])
                df_lbl = pd.read_csv(lbl_res["file_path"])
                merged = pd.merge(df_feat, df_lbl, on=["resource_id", "window_end_time"])
                data[service][split] = merged

        # ---------------------------------------------------------
        # REPORT 1: Correlation Tables
        # ---------------------------------------------------------
        print("=== ITEM 1: FEATURE-TO-LABEL CORRELATIONS ===")
        for service in services:
            print(f"\n--- {service.upper()} ---")
            df = data[service]["train"]
            num_cols = [c for c in df.columns if c not in ["resource_id", "window_end_time", "utilization_profile", "label_version", "label_generation_timestamp", "label_generation_method"] and pd.api.types.is_numeric_dtype(df[c])]
            
            for target in ["optimization_potential", "performance_risk"]:
                corrs = {}
                for c in num_cols:
                    v = df[[c, target]].dropna()
                    if len(v) > 1 and v[c].std() > 0 and v[target].std() > 0:
                        corrs[c] = v[c].corr(v[target])
                    else:
                        corrs[c] = 0.0
                sorted_c = sorted(corrs.items(), key=lambda x: abs(x[1]), reverse=True)
                print(f"Top 5 correlated features with '{target}':")
                for feat, val in sorted_c[:5]:
                    print(f"  {feat:<30}: {val:+.4f}")

        # ---------------------------------------------------------
        # REPORT 2: Train/Test Disjointness Check
        # ---------------------------------------------------------
        print("\n=== ITEM 2: TRAIN / TEST DISJOINTNESS & OVERLAP CHECK ===")
        for service in services:
            tr_res = set(data[service]["train"]["resource_id"].unique())
            val_res = set(data[service]["validation"]["resource_id"].unique())
            te_res = set(data[service]["test"]["resource_id"].unique())
            
            overlap_tr_te = tr_res.intersection(te_res)
            overlap_tr_val = tr_res.intersection(val_res)
            print(f"{service.upper()}: Train resources={len(tr_res)}, Val={len(val_res)}, Test={len(te_res)}.")
            print(f"  Train vs Test ID Overlap: {len(overlap_tr_te)} (set={overlap_tr_te})")
            print(f"  Train vs Val ID Overlap:  {len(overlap_tr_val)} (set={overlap_tr_val})")

        # ---------------------------------------------------------
        # REPORT 3: Explanation of 0.9570
        # ---------------------------------------------------------
        print("\n=== ITEM 3: EXPLANATION OF 0.9570 VALUE ===")
        print("S3 Inactive Bucket formula: (0.023 - 0.0036) / 0.023 = 0.843478... -> round(0.8435)")
        print("EC2 Inactive Instance formulas:")
        print("  m5.large  -> t3.micro: (0.0960 - 0.0104) / 0.0960 = 0.891666... -> round(0.8917)")
        print("  c6g.xlarge-> t3.micro: (0.1360 - 0.0104) / 0.1360 = 0.923529... -> round(0.9235)")

        # ---------------------------------------------------------
        # REPORT 4: Raw Telemetry Inspection (Bursty EC2)
        # ---------------------------------------------------------
        print("\n=== ITEM 4: RAW HOURLY TELEMETRY FOR 2 BURSTY EC2 RESOURCES ===")
        r1 = db.query(TelemetryMetric).filter(TelemetryMetric.resource_id == "synth-ec2-bursty-01", TelemetryMetric.metric_name == "CPUUtilization").order_by(TelemetryMetric.timestamp.asc()).all()
        r2 = db.query(TelemetryMetric).filter(TelemetryMetric.resource_id == "synth-ec2-bursty-02", TelemetryMetric.metric_name == "CPUUtilization").order_by(TelemetryMetric.timestamp.asc()).all()
        
        print(f"{'Hour':<6} | {'synth-ec2-bursty-01 (t3.micro)':<30} | {'synth-ec2-bursty-02 (t3.medium)':<30}")
        print("-" * 72)
        for h in range(12):
            v1 = r1[h].metric_value
            v2 = r2[h].metric_value
            print(f"H+{h:02d}   | {v1:<30.2f} | {v2:<30.2f}")

    finally:
        db.close()

if __name__ == "__main__":
    run_detailed_report()
