import os
import json
from datetime import datetime
import numpy as np
import pandas as pd
import xgboost as xgb
from sklearn.metrics import (
    accuracy_score, precision_recall_fscore_support, confusion_matrix, roc_auc_score,
    mean_squared_error, mean_absolute_error, r2_score
)
from typing import Dict, Any, List, Tuple
from app.ml.config import EvaluationConfig

class ModelEvaluationError(Exception):
    pass

class ModelEvaluatorPipeline:
    def __init__(self, service_type: str, target_name: str, config: EvaluationConfig):
        """
        Initializes the model evaluator pipeline.
        """
        self.service_type = service_type.lower()
        self.target_name = target_name.lower()
        self.config = config
        
        self.classes_list = ["Inactive", "Low_Utility", "Steady", "Bursty", "Cyclic"]
        self.class_map = {cls: idx for idx, cls in enumerate(self.classes_list)}

    def load_model_and_metadata(self, model_version: str) -> Tuple[Any, Dict[str, Any]]:
        """Loads the XGBoost model binary and its companion JSON metadata."""
        model_filename = f"model_{self.service_type}_{self.target_name}_{model_version}.json"
        metadata_filename = f"model_{self.service_type}_{self.target_name}_{model_version}_metadata.json"
        
        model_path = os.path.join(self.config.models_location, model_filename)
        metadata_path = os.path.join(self.config.models_location, metadata_filename)

        if not os.path.exists(model_path) or not os.path.exists(metadata_path):
            raise ModelEvaluationError(f"Model files not found for {self.service_type} target {self.target_name} at version {model_version}.")

        with open(metadata_path, "r") as f:
            metadata = json.load(f)

        is_classifier = self.target_name == "utilization_profile"
        if is_classifier:
            model = xgb.XGBClassifier()
        else:
            model = xgb.XGBRegressor()

        model.load_model(model_path)
        return model, metadata

    def load_and_preprocess_split(self, split: str, metadata: Dict[str, Any]) -> Tuple[pd.DataFrame, pd.Series]:
        """Loads and preprocesses a split, transforming categorical columns based on metadata mapping."""
        features_filename = f"dataset_{self.service_type}_{split}.csv"
        labels_filename = f"labels_{self.service_type}_{split}.csv"
        
        features_path = os.path.join(self.config.datasets_location, features_filename)
        labels_path = os.path.join(self.config.datasets_location, labels_filename)

        if not os.path.exists(features_path) or not os.path.exists(labels_path):
            # Check Parquet fallback
            features_path = features_path.replace(".csv", ".parquet")
            labels_path = labels_path.replace(".csv", ".parquet")
            if not os.path.exists(features_path) or not os.path.exists(labels_path):
                raise ModelEvaluationError(f"Dataset split files for '{split}' not found.")

        if features_path.endswith(".csv"):
            df_feat = pd.read_csv(features_path)
            df_lbl = pd.read_csv(labels_path)
        else:
            df_feat = pd.read_parquet(features_path)
            df_lbl = pd.read_parquet(labels_path)

        # Merge on keys
        merged = pd.merge(df_feat, df_lbl, on=["resource_id", "window_end_time"])
        if merged.empty:
            raise ModelEvaluationError(f"Joined split dataset is empty for {split}.")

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

        # Extract target y
        if self.target_name == "utilization_profile":
            y = df_processed["utilization_profile"].map(self.class_map)
            if y.isna().any():
                raise ModelEvaluationError("Invalid classes found in target Utilization Profile.")
        else:
            y = df_processed[self.target_name]

        return X, y

    def evaluate_performance(self, model: Any, X: pd.DataFrame, y: pd.Series) -> Dict[str, Any]:
        """Calculates evaluation metrics for the given dataset split."""
        is_classifier = self.target_name == "utilization_profile"
        preds = model.predict(X)

        if is_classifier:
            acc = accuracy_score(y, preds)
            precision, recall, f1, _ = precision_recall_fscore_support(y, y_pred=preds, average="macro", zero_division=0)
            cm = confusion_matrix(y, preds, labels=list(range(len(self.classes_list))))

            # Conditional ROC-AUC
            roc_auc = "N/A"
            unique_classes = np.unique(y)
            if len(unique_classes) > 1:
                try:
                    probs = model.predict_proba(X)
                    # Check if multi-class classification
                    if len(self.classes_list) > 2:
                        # Use OvR ROC-AUC
                        roc_auc = float(roc_auc_score(y, probs, multi_class="ovr", labels=list(range(len(self.classes_list)))))
                    else:
                        roc_auc = float(roc_auc_score(y, probs[:, 1]))
                except Exception:
                    roc_auc = "N/A"

            return {
                "accuracy": float(acc),
                "precision_macro": float(precision),
                "recall_macro": float(recall),
                "f1_score_macro": float(f1),
                "roc_auc": roc_auc,
                "confusion_matrix": cm.tolist()
            }
        else:
            # Regressors: clamp predictions to [0, 1]
            preds = np.clip(preds, 0.0, 1.0)
            mse = mean_squared_error(y, preds)
            rmse = np.sqrt(mse)
            mae = mean_absolute_error(y, preds)
            r2 = r2_score(y, preds)
            return {
                "mean_squared_error": float(mse),
                "root_mean_squared_error": float(rmse),
                "mean_absolute_error": float(mae),
                "r2_score": float(r2) if not pd.isna(r2) else 0.0
            }

    def evaluate_model(self, model_version: str) -> Dict[str, Any]:
        """Runs train/val/test split predictions, audits thresholds, and evaluates drift."""
        # 1. Load model and metadata
        model, metadata = self.load_model_and_metadata(model_version)

        # 2. Ingest splits
        X_train, y_train = self.load_and_preprocess_split("train", metadata)
        X_val, y_val = self.load_and_preprocess_split("val", metadata)
        X_test, y_test = self.load_and_preprocess_split("test", metadata)

        # 3. Calculate metrics across splits
        metrics_train = self.evaluate_performance(model, X_train, y_train)
        metrics_val = self.evaluate_performance(model, X_val, y_val)
        metrics_test = self.evaluate_performance(model, X_test, y_test)

        # 4. Auditor Rules (Overfitting, Underfitting, Target Limits)
        status = "PASS"
        failures = []
        warnings = []

        is_classifier = self.target_name == "utilization_profile"

        # Generalization Auditing (Config-driven gaps check)
        if is_classifier:
            # Overfitting gap based on Macro F1
            train_f1 = metrics_train["f1_score_macro"]
            test_f1 = metrics_test["f1_score_macro"]
            if train_f1 > 0:
                gap = (train_f1 - test_f1) / train_f1
                if gap > self.config.max_overfit_gap_pct:
                    warnings.append(
                        f"Overfitting Warning: Training F1-score ({train_f1:.4f}) is significantly higher "
                        f"than Test F1-score ({test_f1:.4f}). Generalization gap is {gap*100.0:.2f}%."
                    )
            
            # Underfitting check
            if test_f1 < (self.config.min_f1_macro + 0.08) and test_f1 >= self.config.min_f1_macro:
                warnings.append(f"Underfitting Warning: Borderline classification performance. Macro F1 ({test_f1:.4f}) is close to target threshold.")
            
            # Target checks
            if metrics_test["accuracy"] < self.config.min_accuracy:
                failures.append(f"Performance Check Failure: Test accuracy ({metrics_test['accuracy']:.4f}) is below threshold of {self.config.min_accuracy}.")
            if metrics_test["f1_score_macro"] < self.config.min_f1_macro:
                failures.append(f"Performance Check Failure: Test macro F1 ({metrics_test['f1_score_macro']:.4f}) is below threshold of {self.config.min_f1_macro}.")
        else:
            # Overfitting gap based on RMSE
            train_rmse = metrics_train["root_mean_squared_error"]
            test_rmse = metrics_test["root_mean_squared_error"]
            if test_rmse > 0:
                gap = (test_rmse - train_rmse) / test_rmse
                if gap > self.config.max_overfit_gap_pct:
                    warnings.append(
                        f"Overfitting Warning: Test RMSE ({test_rmse:.4f}) is significantly worse than "
                        f"Training RMSE ({train_rmse:.4f}). Generalization gap is {gap*100.0:.2f}%."
                    )

            # Underfitting check
            if test_rmse > (self.config.max_rmse - 0.05) and test_rmse <= self.config.max_rmse:
                warnings.append(f"Underfitting Warning: Borderline regression performance. Test RMSE ({test_rmse:.4f}) is close to target threshold.")

            # Target checks
            if metrics_test["root_mean_squared_error"] > self.config.max_rmse:
                failures.append(f"Performance Check Failure: Test RMSE ({metrics_test['root_mean_squared_error']:.4f}) exceeds threshold of {self.config.max_rmse}.")
            if metrics_test["mean_absolute_error"] > self.config.max_mae:
                failures.append(f"Performance Check Failure: Test MAE ({metrics_test['mean_absolute_error']:.4f}) exceeds threshold of {self.config.max_mae}.")
            if metrics_test["r2_score"] < self.config.min_r2:
                failures.append(f"Performance Check Failure: Test R2 score ({metrics_test['r2_score']:.4f}) falls below threshold of {self.config.min_r2}.")

        if failures:
            status = "FAIL"
        elif warnings:
            status = "PASS_WITH_WARNINGS"
        else:
            status = "PASS"

        return {
            "service_type": self.service_type,
            "target_name": self.target_name,
            "model_version": model_version,
            "evaluation_timestamp": datetime.now().isoformat(),
            "readiness_status": status,
            "failures": failures,
            "warnings": warnings,
            "metrics": {
                "train": metrics_train,
                "validation": metrics_val,
                "test": metrics_test
            },
            "train_test_gap": {
                "metric_used": "f1_score_macro" if is_classifier else "root_mean_squared_error",
                "train_score": train_f1 if is_classifier else train_rmse,
                "test_score": test_f1 if is_classifier else test_rmse
            },
            "model_metadata": metadata
        }
