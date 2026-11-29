import os
import json
import numpy as np
import pandas as pd
import xgboost as xgb
import shap
from typing import Dict, Any, List, Tuple

class ModelExplainabilityError(Exception):
    pass

class ModelExplainer:
    def __init__(self, service_type: str, target_name: str, models_dir: str, datasets_dir: str, evaluation_reports_dir: str):
        """
        Initializes the model explainer with service, target, and data paths.
        """
        self.service_type = service_type.lower()
        self.target_name = target_name.lower()
        self.models_dir = models_dir
        self.datasets_dir = datasets_dir
        self.evaluation_reports_dir = evaluation_reports_dir
        
        self.classes_list = ["Inactive", "Low_Utility", "Steady", "Bursty", "Cyclic"]
        self.class_map = {cls: idx for idx, cls in enumerate(self.classes_list)}

    def load_model_and_metadata(self, model_version: str) -> Tuple[Any, Dict[str, Any]]:
        """Loads the XGBoost model binary and its companion JSON metadata."""
        model_filename = f"model_{self.service_type}_{self.target_name}_{model_version}.json"
        metadata_filename = f"model_{self.service_type}_{self.target_name}_{model_version}_metadata.json"
        
        model_path = os.path.join(self.models_dir, model_filename)
        metadata_path = os.path.join(self.models_dir, metadata_filename)

        if not os.path.exists(model_path) or not os.path.exists(metadata_path):
            raise ModelExplainabilityError(f"Model files not found for {self.service_type} target {self.target_name} at version {model_version}.")

        with open(metadata_path, "r") as f:
            metadata = json.load(f)

        is_classifier = self.target_name == "utilization_profile"
        if is_classifier:
            model = xgb.XGBClassifier()
        else:
            model = xgb.XGBRegressor()

        model.load_model(model_path)
        return model, metadata

    def load_test_split(self, metadata: Dict[str, Any]) -> Tuple[pd.DataFrame, pd.Series, List[str], List[str]]:
        """Loads and preprocesses the test split, returning features X, labels y, resource_ids, and windows."""
        features_filename = f"dataset_{self.service_type}_test.csv"
        labels_filename = f"labels_{self.service_type}_test.csv"
        
        features_path = os.path.join(self.datasets_dir, features_filename)
        labels_path = os.path.join(self.datasets_dir, labels_filename)

        if not os.path.exists(labels_path):
            labels_dir_alt = self.datasets_dir.replace("datasets", "labels")
            labels_path_alt = os.path.join(labels_dir_alt, labels_filename)
            if os.path.exists(labels_path_alt):
                labels_path = labels_path_alt

        if not os.path.exists(features_path) or not os.path.exists(labels_path):
            # Check Parquet fallback
            features_path = features_path.replace(".csv", ".parquet")
            labels_path = labels_path.replace(".csv", ".parquet")
            if not os.path.exists(labels_path):
                labels_dir_alt = self.datasets_dir.replace("datasets", "labels")
                labels_path_alt = os.path.join(labels_dir_alt, labels_filename.replace(".csv", ".parquet"))
                if os.path.exists(labels_path_alt):
                    labels_path = labels_path_alt
            if not os.path.exists(features_path) or not os.path.exists(labels_path):
                raise ModelExplainabilityError(f"Test split dataset files not found in {self.datasets_dir} or {self.datasets_dir.replace('datasets', 'labels')}.")

        if features_path.endswith(".csv"):
            df_feat = pd.read_csv(features_path)
            df_lbl = pd.read_csv(labels_path)
        else:
            df_feat = pd.read_parquet(features_path)
            df_lbl = pd.read_parquet(labels_path)

        # Merge on keys
        merged = pd.merge(df_feat, df_lbl, on=["resource_id", "window_end_time"])
        if merged.empty:
            raise ModelExplainabilityError(f"Joined test split is empty.")

        ordered_features = metadata["ordered_features"]
        categorical_encodings = metadata.get("categorical_encodings", {})

        # Process categories
        df_processed = merged.copy()
        for col, categories in categorical_encodings.items():
            if col in df_processed.columns:
                mapped_vals = []
                for val in df_processed[col].astype(str):
                    if val in categories:
                        mapped_vals.append(float(categories.index(val)))
                    else:
                        mapped_vals.append(-1.0)
                df_processed[col] = mapped_vals
                df_processed[col] = df_processed[col].astype(np.float64)

        X = df_processed[ordered_features]
        resource_ids = df_processed["resource_id"].tolist()
        window_ends = df_processed["window_end_time"].tolist()

        if self.target_name == "utilization_profile":
            y = df_processed["utilization_profile"].map(self.class_map)
        else:
            y = df_processed[self.target_name]

        return X, y, resource_ids, window_ends

    def load_evaluation_metrics(self) -> Dict[str, float]:
        """Loads MAE and RMSE metrics from Sprint 8B.6 evaluation report if available."""
        eval_filename = f"evaluation_{self.service_type}_{self.target_name}.json"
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

    def compute_explanations(self, model_version: str) -> Dict[str, Any]:
        """
        Computes SHAP explanations:
        - Global feature importance on the test split
        - Detailed local explanations for test samples with top positive and negative features
        - Verification metrics references
        """
        model, metadata = self.load_model_and_metadata(model_version)
        X, y, resource_ids, window_ends = self.load_test_split(metadata)
        
        # Instantiate TreeExplainer
        explainer = shap.TreeExplainer(model)
        shap_values = explainer.shap_values(X)

        # Standarize shap_values shape for multiclass classifier:
        # shap_values can be returned as list of length num_classes, we stack them.
        is_classifier = self.target_name == "utilization_profile"
        if is_classifier:
            if isinstance(shap_values, list):
                shap_values = np.stack(shap_values, axis=2)
            # If shape is 2D but should be 3D (e.g. binary classification in shap), shape is (num_samples, num_features)
            # Standard output is (num_samples, num_features, num_classes)
            if len(shap_values.shape) == 2:
                # Add class axis
                shap_values = np.expand_dims(shap_values, axis=2)

        # 1. Global Explanations (Feature Importance)
        if is_classifier:
            # Average across sample axis and class axis
            global_contribs = np.abs(shap_values).mean(axis=(0, 2))
        else:
            global_contribs = np.abs(shap_values).mean(axis=0)

        global_importance = {}
        for feat, val in zip(X.columns, global_contribs):
            global_importance[feat] = float(val)
        
        sorted_global = dict(sorted(global_importance.items(), key=lambda item: item[1], reverse=True))

        # Base / Expected Value
        expected_val = explainer.expected_value
        if isinstance(expected_val, np.ndarray):
            expected_val = expected_val.tolist()
        elif isinstance(expected_val, list):
            expected_val = [float(v) for v in expected_val]
        else:
            expected_val = float(expected_val)

        # 2. Local Explanations per Row
        local_explanations = []
        predictions = model.predict(X)
        if is_classifier:
            predict_probas = model.predict_proba(X)

        for i in range(len(X)):
            res_id = resource_ids[i]
            win_end = window_ends[i]
            
            row_features = X.iloc[i].to_dict()
            pred = predictions[i]

            if is_classifier:
                present_classes = metadata.get("present_classes", self.classes_list)
                pred_class_idx = int(pred)
                pred_class_name = present_classes[pred_class_idx] if pred_class_idx < len(present_classes) else self.classes_list[pred_class_idx]
                confidence = float(predict_probas[i][pred_class_idx])
                
                # Fetch base value and contributions for predicted class
                if isinstance(expected_val, list):
                    base_val_local = expected_val[pred_class_idx]
                else:
                    base_val_local = expected_val

                # Multiclass SHAP shape: (num_samples, num_features, num_classes)
                # Slice by pred_class_idx
                row_contribs = shap_values[i, :, pred_class_idx]
                
                # Reconstructed prediction in margin (logit) space
                reconstructed_pred = float(base_val_local + np.sum(row_contribs))
                
                prediction_info = {
                    "predicted_class_index": pred_class_idx,
                    "predicted_class_name": pred_class_name,
                    "confidence_score": confidence,
                    "reconstructed_prediction_margin": reconstructed_pred
                }
            else:
                pred_val = float(pred)
                base_val_local = expected_val
                row_contribs = shap_values[i, :]
                reconstructed_pred = float(base_val_local + np.sum(row_contribs))
                
                # Load evaluation metrics for reference
                eval_metrics = self.load_evaluation_metrics()
                
                prediction_info = {
                    "predicted_value": pred_val,
                    "evaluation_reference": {
                        "mae": float(eval_metrics["mae"]),
                        "rmse": float(eval_metrics["rmse"])
                    },
                    "reconstructed_prediction": reconstructed_pred
                }

            # Map contributions with actual values
            contributions = []
            for col_name, shap_val in zip(X.columns, row_contribs):
                contributions.append({
                    "feature_name": col_name,
                    "actual_value": row_features[col_name],
                    "shap_contribution": float(shap_val)
                })

            # Separate and rank positive/negative contributors
            pos_contribs = [c for c in contributions if c["shap_contribution"] > 0]
            neg_contribs = [c for c in contributions if c["shap_contribution"] < 0]

            pos_contribs = sorted(pos_contribs, key=lambda c: c["shap_contribution"], reverse=True)
            neg_contribs = sorted(neg_contribs, key=lambda c: c["shap_contribution"], reverse=False)

            local_explanations.append({
                "resource_id": res_id,
                "window_end_time": win_end,
                "base_value": float(base_val_local),
                "prediction_info": prediction_info,
                "top_positive_contributors": pos_contribs,
                "top_negative_contributors": neg_contribs,
                "all_contributions": contributions
            })

        return {
            "service_type": self.service_type,
            "target_name": self.target_name,
            "model_version": model_version,
            "shap_expected_base_value": expected_val,
            "global_feature_importance": sorted_global,
            "local_explanations": local_explanations
        }
