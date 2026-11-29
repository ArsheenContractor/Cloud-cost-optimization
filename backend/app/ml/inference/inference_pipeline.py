import os
import json
from datetime import datetime, timezone
import numpy as np
import pandas as pd
import xgboost as xgb
from typing import Dict, Any, List, Tuple
from app.ml.inference.schemas import (
    ServiceBatchInferenceResult, BatchInferenceSummary, ResourcePredictionResult,
    UtilizationProfilePrediction, TargetPrediction
)

class InferenceValidationError(Exception):
    pass

class OfflineInferencePipeline:
    def __init__(self, service_type: str, models_dir: str, evaluation_reports_dir: str, predictions_output_dir: str):
        """
        Initializes the offline inference pipeline with paths.
        """
        self.service_type = service_type.lower()
        if self.service_type not in ["ec2", "s3", "lambda"]:
            raise InferenceValidationError(f"Unsupported service type: '{self.service_type}'. Supported: ec2, s3, lambda.")
            
        self.models_dir = models_dir
        self.evaluation_reports_dir = evaluation_reports_dir
        self.predictions_output_dir = predictions_output_dir
        
        self.targets = ["utilization_profile", "optimization_potential", "performance_risk"]
        self.classes_list = ["Inactive", "Low_Utility", "Steady", "Bursty", "Cyclic"]
        self.class_map = {cls: idx for idx, cls in enumerate(self.classes_list)}

    def load_and_verify_compatibility(self, model_version: str) -> Dict[str, Dict[str, Any]]:
        """
        Loads metadata files for all three targets and verifies their cross-compatibility.
        Raises InferenceValidationError if there are any mismatches in versions or feature lists.
        """
        target_metadata = {}
        provenance = {}

        for target in self.targets:
            metadata_filename = f"model_{self.service_type}_{target}_{model_version}_metadata.json"
            metadata_path = os.path.join(self.models_dir, metadata_filename)

            if not os.path.exists(metadata_path):
                raise InferenceValidationError(f"Required model metadata file not found: '{metadata_path}'.")

            with open(metadata_path, "r") as f:
                meta = json.load(f)
            
            target_metadata[target] = meta
            provenance[target] = {
                "model_version": model_version,
                "model_file": f"model_{self.service_type}_{target}_{model_version}.json"
            }

        # Cross-verify compatibility across targets
        ref_target = self.targets[0]
        ref_meta = target_metadata[ref_target]
        
        ref_model_ver = ref_meta.get("model_version")
        ref_feat_ver = ref_meta.get("feature_version")
        ref_dataset_ver = ref_meta.get("dataset_version")
        ref_features = ref_meta.get("ordered_features", [])

        for target in self.targets[1:]:
            meta = target_metadata[target]
            if meta.get("model_version") != ref_model_ver:
                raise InferenceValidationError(
                    f"Model compatibility error: version mismatch for target '{target}'. "
                    f"Expected model version '{ref_model_ver}', got '{meta.get('model_version')}'."
                )
            if meta.get("feature_version") != ref_feat_ver:
                raise InferenceValidationError(
                    f"Model compatibility error: feature version mismatch for target '{target}'. "
                    f"Expected feature version '{ref_feat_ver}', got '{meta.get('feature_version')}'."
                )
            if meta.get("dataset_version") != ref_dataset_ver:
                raise InferenceValidationError(
                    f"Model compatibility error: dataset version mismatch for target '{target}'. "
                    f"Expected dataset version '{ref_dataset_ver}', got '{meta.get('dataset_version')}'."
                )
            if meta.get("ordered_features", []) != ref_features:
                raise InferenceValidationError(
                    f"Model compatibility error: ordered_features mismatch for target '{target}'."
                )

        return target_metadata

    def load_evaluation_metrics(self, target: str) -> Dict[str, float]:
        """Loads reference MAE/RMSE metrics from Sprint 8B.6 evaluation reports."""
        eval_filename = f"evaluation_{self.service_type}_{target}.json"
        eval_path = os.path.join(self.evaluation_reports_dir, eval_filename)
        
        metrics = {"mae": 0.0, "rmse": 0.0}
        if os.path.exists(eval_path):
            try:
                with open(eval_path, "r") as f:
                    eval_data = json.load(f)
                test_metrics = eval_data.get("metrics", {}).get("test", {})
                metrics["mae"] = test_metrics.get("mean_absolute_error", 0.0)
                metrics["rmse"] = test_metrics.get("root_mean_squared_error", 0.0)
            except Exception:
                pass
        return metrics

    def run_batch_inference(self, features_df_input: pd.DataFrame, model_version: str) -> ServiceBatchInferenceResult:
        """
        Runs batch predictions while strictly preserving row order and identifiers.
        Handles unseen categories as -1.0, validates schemas, and exports JSON batch outputs.
        """
        # 1. Load and check compatibility
        target_metadata = self.load_and_verify_compatibility(model_version)
        ref_meta = target_metadata[self.targets[0]]
        ordered_features = ref_meta["ordered_features"]
        categorical_encodings = ref_meta.get("categorical_encodings", {})

        # 2. Basic identifiers validation
        for col in ["resource_id", "window_end_time"]:
            if col not in features_df_input.columns:
                raise InferenceValidationError(f"Input features dataset is missing required identifier column: '{col}'.")

        # 3. Features schema validation
        missing_features = [f for f in ordered_features if f not in features_df_input.columns]
        if missing_features:
            raise InferenceValidationError(f"Input features dataset is missing required feature columns: {missing_features}")

        # 4. Prepare preprocessed Matrix X (reordering columns & applying categorical encodings)
        # Note: We work on a copy to preserve row order and identifiers
        df_proc = features_df_input.copy()
        
        warnings_map = {i: [] for i in range(len(features_df_input))}

        for col, categories in categorical_encodings.items():
            mapped_vals = []
            for idx, val in enumerate(df_proc[col].astype(str)):
                if val in categories:
                    mapped_vals.append(float(categories.index(val)))
                else:
                    mapped_vals.append(-1.0)
                    warnings_map[idx].append(f"Unseen category value '{val}' in column '{col}' mapped to -1.0.")
            df_proc[col] = mapped_vals
            df_proc[col] = df_proc[col].astype(np.float64)

        X = df_proc[ordered_features]

        # Verify numeric types
        for col in X.columns:
            if not pd.api.types.is_numeric_dtype(X[col]):
                try:
                    X[col] = pd.to_numeric(X[col])
                except Exception:
                    raise InferenceValidationError(f"Column '{col}' contains non-numeric data types that cannot be parsed.")

        # 5. Load model binaries and run predictions
        predictions = {}
        probabilities = {}
        provenance = {}

        for target in self.targets:
            model_filename = f"model_{self.service_type}_{target}_{model_version}.json"
            model_path = os.path.join(self.models_dir, model_filename)

            if not os.path.exists(model_path):
                raise InferenceValidationError(f"Required model binary not found: '{model_path}'.")

            provenance[target] = {
                "model_version": model_version,
                "model_file": model_filename
            }

            if target == "utilization_profile":
                model = xgb.XGBClassifier()
                model.load_model(model_path)
                preds = model.predict(X)
                probas = model.predict_proba(X)
                
                predictions[target] = preds
                probabilities[target] = probas
            else:
                model = xgb.XGBRegressor()
                model.load_model(model_path)
                preds = model.predict(X)
                
                # Clamp continuous predictions to [0, 1]
                clamped_preds = np.clip(preds, 0.0, 1.0)
                predictions[target] = clamped_preds

        # Load reference metrics
        opt_ref = self.load_evaluation_metrics("optimization_potential")
        risk_ref = self.load_evaluation_metrics("performance_risk")

        # 6. Build Standardized predictions list (preserving original row order)
        predictions_list = []
        rows_with_warnings_count = 0

        for i in range(len(features_df_input)):
            res_id = features_df_input.loc[i, "resource_id"]
            win_end = features_df_input.loc[i, "window_end_time"]
            
            row_warnings = warnings_map[i]
            if row_warnings:
                rows_with_warnings_count += 1

            # Decode Utilization Profile using metadata-defined present_classes
            util_meta = target_metadata.get("utilization_profile", {})
            present_classes = util_meta.get("present_classes", self.classes_list)

            cls_idx = int(predictions["utilization_profile"][i])
            cls_name = present_classes[cls_idx] if cls_idx < len(present_classes) else self.classes_list[cls_idx]

            row_probas = {c: 0.0 for c in self.classes_list}
            for c_i, c_n in enumerate(present_classes):
                if c_i < len(probabilities["utilization_profile"][i]):
                    row_probas[c_n] = float(probabilities["utilization_profile"][i][c_i])

            util_pred = UtilizationProfilePrediction(
                predicted_class=cls_name,
                probabilities=row_probas
            )

            # Build Continuous targets
            opt_pred = TargetPrediction(
                predicted_value=float(predictions["optimization_potential"][i]),
                error_mae_ref=float(opt_ref["mae"]),
                error_rmse_ref=float(opt_ref["rmse"])
            )

            risk_pred = TargetPrediction(
                predicted_value=float(predictions["performance_risk"][i]),
                error_mae_ref=float(risk_ref["mae"]),
                error_rmse_ref=float(risk_ref["rmse"])
            )

            res_res = ResourcePredictionResult(
                resource_id=res_id,
                window_end_time=win_end,
                utilization_profile=util_pred,
                optimization_potential=opt_pred,
                performance_risk=risk_pred,
                model_provenance=provenance,
                inference_timestamp=datetime.now(timezone.utc).isoformat(),
                warnings=row_warnings
            )
            predictions_list.append(res_res)

        # 7. Calculate Batch Summary
        summary = BatchInferenceSummary(
            total_rows_processed=len(features_df_input),
            successful_predictions=len(features_df_input),
            rows_with_warnings=rows_with_warnings_count,
            failed_rows=0,
            inference_timestamp=datetime.now(timezone.utc).isoformat()
        )

        batch_result = ServiceBatchInferenceResult(
            service_type=self.service_type,
            summary=summary,
            predictions=predictions_list
        )

        # 8. Export result to predictions JSON file
        os.makedirs(self.predictions_output_dir, exist_ok=True)
        export_filename = f"predictions_{self.service_type}_batch.json"
        export_path = os.path.join(self.predictions_output_dir, export_filename)
        
        with open(export_path, "w") as f:
            json.dump(batch_result.dict(), f, indent=2)

        return batch_result
