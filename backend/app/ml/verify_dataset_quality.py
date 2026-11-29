import os
import shutil
import json
import pandas as pd
from datetime import datetime, timezone
from app.database import SessionLocal
from app.ml.config import QualityConfig
from app.ml.quality.analyzer import DatasetAnalyzer
from app.ml.quality.statistics import calculate_drift_metrics, calculate_feature_correlations
from app.ml.quality.readiness import ReadinessEvaluator
from app.ml.quality.reporter import QualityReporter
from app.ml.registry import DatasetRegistry
from app.ml.labels import LabelRegistry

def run_quality_verification():
    print("=== Sprint 8B.4: Dataset Quality & Training Readiness Verification ===")
    
    db = SessionLocal()
    try:
        # Create config
        config = QualityConfig(
            min_sample_count=5,          # Low sample threshold for test ease
            correlation_threshold=0.85,
            correlation_method="pearson",
            max_drift_threshold=0.15,    # Drift alert limit
            output_location="./verification_quality_reports"
        )

        temp_dir = "./verification_quality_temp"
        if os.path.exists(temp_dir):
            shutil.rmtree(temp_dir)
        os.makedirs(temp_dir, exist_ok=True)
        
        if os.path.exists(config.output_location):
            shutil.rmtree(config.output_location)

        # 1. Setup mock features list for EC2
        service = "ec2"
        features_list = [
            "cpu_util_mean", "cpu_util_max", "cpu_util_min",
            "net_total_mb_mean", "net_total_mb_max"
        ]
        label_columns = ["utilization_profile", "optimization_potential", "performance_risk"]

        # 2. Write Mock Train / Val / Test datasets
        print("\n1. Creating Mock Train, Val, and Test Splits...")
        
        # Train split (Normal)
        train_feats = pd.DataFrame([
            {"resource_id": f"i-{i}", "window_end_time": "2026-07-15T00:00:00+00:00",
             "cpu_util_mean": 10.0 + i, "cpu_util_max": 20.0 + i, "cpu_util_min": 5.0 + i,
             "net_total_mb_mean": 5.0, "net_total_mb_max": 10.0}
            for i in range(10)
        ])
        train_labels = pd.DataFrame([
            {"resource_id": f"i-{i}", "window_end_time": "2026-07-15T00:00:00+00:00",
             "utilization_profile": "Cyclic" if i % 2 == 0 else "Steady",
             "optimization_potential": 0.45, "performance_risk": 0.05,
             "label_version": "1.0.0", "label_generation_timestamp": "2026-07-15T00:00:00+00:00",
             "label_generation_method": "oracle"}
            for i in range(10)
        ])
        
        # Test split (With Drift injected: CPU values are shifted up by 50%!)
        test_feats = pd.DataFrame([
            {"resource_id": f"i-{i+20}", "window_end_time": "2026-07-15T00:00:00+00:00",
             "cpu_util_mean": 45.0 + i, "cpu_util_max": 65.0 + i, "cpu_util_min": 35.0 + i,
             "net_total_mb_mean": 5.0, "net_total_mb_max": 10.0}
            for i in range(10)
        ])
        test_labels = pd.DataFrame([
            {"resource_id": f"i-{i+20}", "window_end_time": "2026-07-15T00:00:00+00:00",
             "utilization_profile": "Steady",
             "optimization_potential": 0.10, "performance_risk": 0.35,
             "label_version": "1.0.0", "label_generation_timestamp": "2026-07-15T00:00:00+00:00",
             "label_generation_method": "oracle"}
            for i in range(10)
        ])

        # Write metadata JSON companion file
        def write_meta(file_path):
            meta_path = file_path.replace(".csv", "_metadata.json")
            meta = {
                "feature_version": "2.0.0",
                "dataset_version": "2.0.0",
                "label_version": "1.0.0",
                "service_type": "ec2",
                "dataset_split": "train",
                "exclusion_metrics": {
                    "total_samples_processed": 10,
                    "samples_labeled": 10,
                    "samples_excluded_insufficient_telemetry": 0,
                    "exclusion_reasons": {}
                }
            }
            with open(meta_path, "w") as f:
                json.dump(meta, f, indent=2)

        train_feat_path = os.path.join(temp_dir, "dataset_ec2_train.csv")
        train_label_path = os.path.join(temp_dir, "labels_ec2_train.csv")
        train_feats.to_csv(train_feat_path, index=False)
        train_labels.to_csv(train_label_path, index=False)
        write_meta(train_feat_path)
        write_meta(train_label_path)

        test_feat_path = os.path.join(temp_dir, "dataset_ec2_test.csv")
        test_label_path = os.path.join(temp_dir, "labels_ec2_test.csv")
        test_feats.to_csv(test_feat_path, index=False)
        test_labels.to_csv(test_label_path, index=False)
        write_meta(test_feat_path)
        write_meta(test_label_path)
        
        print("[OK] Mock files written. S3/Lambda files simulated successfully.")

        # 3. Instantiate Quality Pipeline
        print("\n2. Running Quality Analyzer on Train Split...")
        analyzer = DatasetAnalyzer(service, features_list, label_columns)
        
        merged_df, struct_audit = analyzer.load_and_join_datasets(train_feat_path, train_label_path)
        assert struct_audit["joined_rows"] == 10
        print("[OK] Structural integrity and join matching verified.")

        missing_audit = analyzer.audit_missingness(merged_df)
        assert len(missing_audit["unauthorized_nans"]) == 0
        print("[OK] Authorized missingness check verified.")

        dups_audit = analyzer.audit_duplicates(merged_df)
        assert dups_audit["duplicate_resource_window_keys"] == 0
        print("[OK] Duplicates scan completed (0 duplicate keys).")

        labels_audit = analyzer.audit_labels(merged_df)
        print("[OK] Label distributions calculated.")

        # 4. Check Collinearity
        corr_warnings = calculate_feature_correlations(merged_df, config.correlation_threshold, config.correlation_method)
        print(f"[OK] Correlation audit completed. Highly correlated pairs found: {len(corr_warnings)}.")

        # 5. Check Distribution Drift Heuristics (Train vs. Test)
        print("\n3. Testing Lightweight Heuristic Drift Detection...")
        drift_warnings = calculate_drift_metrics(train_feats, test_feats, config.max_drift_threshold)
        assert len(drift_warnings) > 0  # We shifted CPU by 50%, so drift must be triggered!
        print(f"[OK] Drift checks verified: CPU features exhibits relative drift: {drift_warnings[0]['relative_drift']}.")

        # 6. Evaluate Training Readiness
        print("\n4. Evaluating Training Readiness Status (PASS_WITH_WARNINGS)...")
        evaluator = ReadinessEvaluator(config)
        
        status, failures, warnings = evaluator.evaluate(
            struct_audit,
            missing_audit,
            dups_audit,
            labels_audit,
            corr_warnings,
            drift_warnings,
            split_leakage_detected=False
        )
        assert status == "PASS_WITH_WARNINGS"
        assert len(failures) == 0
        assert len(warnings) > 0  # Should alert on drift
        print(f"[OK] Status evaluation verified. Status: {status}, Warnings: {warnings}")

        # 7. Generate Reports
        print("\n5. Generating JSON and Markdown Reports...")
        report_data = {
            "config": config.model_dump(),
            "readiness_status": status,
            "failures": failures,
            "warnings": warnings,
            "structural_audit": struct_audit,
            "duplicates_audit": dups_audit,
            "labels_audit": labels_audit,
            "correlation_warnings": corr_warnings,
            "drift_warnings": drift_warnings
        }
        
        reporter = QualityReporter(service, config.output_location)
        json_report_path, md_report_path = reporter.export_reports(report_data, "train")
        assert os.path.exists(json_report_path)
        assert os.path.exists(md_report_path)
        print(f"[OK] Quality reports successfully written to: {config.output_location}")

        # 8. Test Fast-Fail Blocking
        print("\n6. Testing Blocking Failure Handling (FAIL status)...")
        # Let's inject a telemetry bound failure (risk value = 2.5) into labels
        bad_labels = train_labels.copy()
        bad_labels.loc[0, "performance_risk"] = 2.5
        
        bad_label_path = os.path.join(temp_dir, "labels_ec2_train_bad.csv")
        bad_labels.to_csv(bad_label_path, index=False)
        write_meta(bad_label_path)
        
        merged_df_bad, struct_audit_bad = analyzer.load_and_join_datasets(train_feat_path, bad_label_path)
        labels_audit_bad = analyzer.audit_labels(merged_df_bad)
        
        status_bad, failures_bad, warnings_bad = evaluator.evaluate(
            struct_audit_bad,
            missing_audit,
            dups_audit,
            labels_audit_bad,
            corr_warnings,
            drift_warnings,
            split_leakage_detected=False
        )
        assert status_bad == "FAIL"
        assert len(failures_bad) > 0
        print(f"[OK] Blocking failure check verified. Status: {status_bad}, Failures: {failures_bad}")

        # Clean up temp folders
        if os.path.exists(temp_dir):
            shutil.rmtree(temp_dir)
        if os.path.exists(config.output_location):
            shutil.rmtree(config.output_location)

        print("\n=== Verification Successful! All quality validation checks passed. ===")

    finally:
        db.close()

if __name__ == "__main__":
    run_quality_verification()
