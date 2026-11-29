import os
import sys
import shutil
import json
import pandas as pd
from datetime import datetime, timezone
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import CloudResource, OptimizationCandidate, ProcessedMetric, TelemetryMetric
from app.ml.dataset.synthetic_scenarios import generate_synthetic_scenarios
from app.ml.config import DatasetConfig, LabelConfig, TrainingConfig
from app.ml.registry import DatasetRegistry
from app.ml.labels import LabelRegistry
from app.ml.export.csv_exporter import CSVDatasetExporter
from app.ml.training.trainer import ModelTrainer, ModelTrainingError
from app.ml.inference.inference_pipeline import OfflineInferencePipeline
from app.ml.explainability.explainer import ModelExplainer
from app.assessment.assessment_engine import AssessmentEngine, ModelCache
from app.decision.legacy_strategies import (
    EC2RecommendationStrategy, S3RecommendationStrategy, LambdaRecommendationStrategy
)

def run_full_pipeline_verification():
    print("==========================================================================")
    print("  Sprint 8B-11: Full End-to-End ML Pipeline Verification & Validation Gate ")
    print("==========================================================================\n")

    # 1. Artifact Clean-Up Strategy
    temp_dir = "./full_verification_temp"
    datasets_dir = "./full_verification_datasets"
    labels_dir = "./full_verification_labels"
    models_dir = "./full_verification_models"
    eval_reports_dir = "./full_verification_eval_reports"
    predictions_dir = "./full_verification_predictions"
    
    for d in [temp_dir, datasets_dir, labels_dir, models_dir, eval_reports_dir, predictions_dir]:
        if os.path.exists(d):
            shutil.rmtree(d, ignore_errors=True)
        os.makedirs(d, exist_ok=True)
    print("[OK] Purged old dataset, label, model, and prediction artifacts.")

    # 2. Database Initialization
    db_path = os.path.join(temp_dir, "verification_pipeline.db")
    engine = create_engine(f"sqlite:///{db_path}")
    SessionLocal = sessionmaker(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()

    try:
        # 3. Generate Synthetic Workload Scenarios
        print("\n--- STEP 1: Generating Synthetic Workload Scenarios ---")
        gen_result = generate_synthetic_scenarios(db, num_resources_per_class=6, hours=72, reset_existing=True)
        assert gen_result["status"] == "success"
        print(f"[OK] Synthetic scenarios generated: {gen_result['total_resources']} resources, {gen_result['total_telemetry']} metrics.")

        # 4. Generate Feature Datasets & Labels for EC2, S3, Lambda
        print("\n--- STEP 2: Dataset Feature Engineering & Label Generation ---")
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
            print(f"\nProcessing service '{service.upper()}'...")
            builder_cls = DatasetRegistry.get_builder(service)
            labeler_cls = LabelRegistry.get_labeler(service)
            
            builder = builder_cls(db, ds_config, csv_exporter)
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

        # 5. MANDATORY VERIFICATION GATES: Dataset Quality & Class Coverage
        print("\n--- STEP 3: Mandatory Verification Gates (Class Coverage >= 5) ---")
        gate_failed = False
        gate_failures = []
        dataset_stats_summary = {}

        for service in services:
            labeler_cls = LabelRegistry.get_labeler(service)
            approved_classes = labeler_cls(db, lbl_config).get_approved_profiles()
            
            # Combine all labeled splits for total class counts check
            lbl_dfs = []
            for split in ["train", "validation", "test"]:
                path = split_paths[service][f"{split}_lbl"]
                if os.path.exists(path):
                    lbl_dfs.append(pd.read_csv(path))
            
            combined_lbl = pd.concat(lbl_dfs, ignore_index=True) if lbl_dfs else pd.DataFrame()
            
            train_lbl_path = split_paths[service]["train_lbl"]
            train_lbl_df = pd.read_csv(train_lbl_path) if os.path.exists(train_lbl_path) else pd.DataFrame()

            unique_resources = combined_lbl["resource_id"].nunique() if not combined_lbl.empty else 0
            profile_counts = combined_lbl["utilization_profile"].value_counts().to_dict() if not combined_lbl.empty else {}
            train_profile_counts = train_lbl_df["utilization_profile"].value_counts().to_dict() if not train_lbl_df.empty else {}

            print(f"\n[Service Quality Report] AWS {service.upper()}:")
            print(f"  - Unique Labeled Resources: {unique_resources}")
            print(f"  - Total Dataset Utilization Profiles: {profile_counts}")
            print(f"  - Training Split Utilization Profiles: {train_profile_counts}")

            # Check performance risk breakdown
            if not combined_lbl.empty:
                high_risk_count = (combined_lbl["performance_risk"] > 0.5).sum()
                low_risk_count = (combined_lbl["performance_risk"] <= 0.5).sum()
                print(f"  - Performance Risk Distribution: High Risk (>0.5)={high_risk_count}, Low Risk (<=0.5)={low_risk_count}")

            dataset_stats_summary[service] = {
                "unique_resources": unique_resources,
                "total_rows": len(combined_lbl),
                "profile_counts": profile_counts,
                "train_profile_counts": train_profile_counts,
                "high_risk_count": int(high_risk_count) if not combined_lbl.empty else 0
            }

            # Enforce gate: minimum >= 5 examples per approved class in dataset
            for cls_name in approved_classes:
                obs_count = profile_counts.get(cls_name, 0)
                if obs_count < 5:
                    gate_failed = True
                    gate_failures.append({
                        "service": service,
                        "class": cls_name,
                        "observed_count": obs_count,
                        "required_count": 5
                    })

        if gate_failed:
            print("\n==========================================================================")
            print("  VERIFICATION GATE FAILED: INSUFFICIENT CLASS REPRESENTATION DETECTED   ")
            print("==========================================================================")
            print("The pipeline execution has been stopped. Training will NOT proceed.\n")
            print(f"{'Service':<12} | {'Class':<18} | {'Observed Count':<16} | {'Required Count':<16}")
            print("-" * 70)
            for failure in gate_failures:
                print(f"{failure['service'].upper():<12} | {failure['class']:<18} | {failure['observed_count']:<16} | {failure['required_count']:<16}")
            print("--------------------------------------------------------------------------\n")
            sys.exit(1)
        else:
            print("\n[PASSED] All mandatory verification gates passed! Every approved class contains >= 5 examples.")

        # 6. Model Training Pipeline
        print("\n--- STEP 4: Model Training Pipeline ---")
        train_config = TrainingConfig(
            max_depth=3,
            learning_rate=0.1,
            n_estimators=15,
            model_version="1.0.0",
            output_location=models_dir
        )

        trained_results = {}

        for service in services:
            print(f"\n--- Training Models for AWS {service.upper()} ---")
            features = DatasetRegistry.get_builder(service)(db, ds_config, csv_exporter).get_features_list()
            trainer = ModelTrainer(service, features, train_config)
            
            splits = split_paths[service]
            res = trainer.run_training(
                splits["train_feat"], splits["train_lbl"],
                splits["validation_feat"], splits["validation_lbl"],
                splits["test_feat"], splits["test_lbl"]
            )
            trained_results[service] = res
            print(f"[OK] Training completed for {service.upper()} (3 targets trained & metadata JSON companion files generated).")

        # 7. Offline Batch Inference Verification
        print("\n--- STEP 5: Offline Batch Inference Verification ---")
        sample_predictions_summary = {}

        for service in services:
            print(f"\nRunning batch inference for AWS {service.upper()}...")
            pipeline = OfflineInferencePipeline(
                service_type=service,
                models_dir=models_dir,
                evaluation_reports_dir=eval_reports_dir,
                predictions_output_dir=predictions_dir
            )
            
            test_feat_df = pd.read_csv(split_paths[service]["test_feat"])
            batch_result = pipeline.run_batch_inference(test_feat_df, train_config.model_version)
            
            assert batch_result.summary.total_rows_processed == len(test_feat_df)
            assert batch_result.summary.successful_predictions == len(test_feat_df)
            
            sample_pred = batch_result.predictions[0]
            print(f"  [OK] Batch inference succeeded. Resource '{sample_pred.resource_id}': "
                  f"Predicted Profile='{sample_pred.utilization_profile.predicted_class}', "
                  f"Opt Potential={sample_pred.optimization_potential.predicted_value:.4f}, "
                  f"Perf Risk={sample_pred.performance_risk.predicted_value:.4f}")
            
            sample_predictions_summary[service] = {
                "resource_id": sample_pred.resource_id,
                "predicted_profile": sample_pred.utilization_profile.predicted_class,
                "opt_potential": sample_pred.optimization_potential.predicted_value,
                "perf_risk": sample_pred.performance_risk.predicted_value,
                "probabilities": sample_pred.utilization_profile.probabilities
            }

        # 8. Explainability (SHAP) Verification
        print("\n--- STEP 6: Model Explainability (SHAP) Verification ---")
        explainer_results_summary = {}

        for service in services:
            print(f"\nComputing SHAP explanations for AWS {service.upper()} (utilization_profile)...")
            explainer = ModelExplainer(
                service_type=service,
                target_name="utilization_profile",
                models_dir=models_dir,
                datasets_dir=datasets_dir,
                evaluation_reports_dir=eval_reports_dir
            )
            
            shap_res = explainer.compute_explanations(train_config.model_version)
            assert "global_feature_importance" in shap_res
            assert "local_explanations" in shap_res
            assert len(shap_res["local_explanations"]) > 0
            
            top_feature = list(shap_res["global_feature_importance"].keys())[0]
            print(f"  [OK] SHAP explanations generated cleanly. Top global feature for {service}: '{top_feature}'.")
            
            explainer_results_summary[service] = {
                "top_global_feature": top_feature,
                "global_importance": shap_res["global_feature_importance"],
                "sample_local_explanations": len(shap_res["local_explanations"])
            }

        # 9. Platform Integration Verification (Assessment & Decision Engines)
        print("\n--- STEP 7: Assessment & Decision Engine Platform Integration Verification ---")
        ModelCache._cache.clear()

        engine_verification_results = {}

        for service in services:
            print(f"\nEvaluating Assessment Engine & Decision Engine for AWS {service.upper()}...")
            # Query a synthetic resource from DB
            res = db.query(CloudResource).filter(CloudResource.resource_type == service).first()
            assert res is not None

            # Mock candidate
            cand = OptimizationCandidate(
                instance_id=res.resource_id,
                rule_name="Underutilized Resource",
                severity="High",
                finding_reason="Idle cpu",
                is_active=True,
                metrics_summary={"cpu": 2.0}
            )
            db.add(cand)
            db.commit()

            assessment = AssessmentEngine.assess_resource(
                db=db,
                resource=res,
                candidate=cand,
                model_version=train_config.model_version,
                models_dir=models_dir,
                evaluation_reports_dir=eval_reports_dir
            )

            assert assessment.ml_applied is True
            assert assessment.utilization_profile in LabelRegistry.get_labeler(service)(db, lbl_config).get_approved_profiles()
            assert 0.0 <= assessment.performance_risk_score <= 1.0
            assert 0.0 <= assessment.optimization_potential_score <= 1.0

            # Test Decision Engine Recommendation Strategy
            if service == "ec2":
                strat = EC2RecommendationStrategy(db)
            elif service == "s3":
                strat = S3RecommendationStrategy(db)
            else:
                strat = LambdaRecommendationStrategy(db)

            rec = strat.generate_recommendations(res)
            assert rec is not None
            assert "decision" in rec
            
            print(f"  [OK] Assessment Engine: ML Applied={assessment.ml_applied}, Profile='{assessment.utilization_profile}'.")
            print(f"  [OK] Decision Engine: Recommended Action='{rec['decision']}' with savings=${rec['savings']:.2f}.")

            engine_verification_results[service] = {
                "ml_applied": assessment.ml_applied,
                "assessed_profile": assessment.utilization_profile,
                "recommended_decision": rec["decision"],
                "savings": rec["savings"]
            }

        print("\n==========================================================================")
        print("  END-TO-END PIPELINE VERIFICATION SUCCESSFUL! ALL TESTS & GATES PASSED   ")
        print("==========================================================================\n")

        return {
            "dataset_stats": dataset_stats_summary,
            "trained_results": trained_results,
            "sample_predictions": sample_predictions_summary,
            "explainability": explainer_results_summary,
            "platform_integration": engine_verification_results
        }

    finally:
        db.close()
        # Clean temporary verification folder
        if os.path.exists(temp_dir):
            shutil.rmtree(temp_dir, ignore_errors=True)

if __name__ == "__main__":
    run_full_pipeline_verification()
