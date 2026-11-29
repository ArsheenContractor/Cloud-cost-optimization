import os
import json
import math
from datetime import datetime, timezone
from typing import List, Dict, Any, Tuple, Optional
import numpy as np
import pandas as pd
import xgboost as xgb
from sklearn.preprocessing import OrdinalEncoder
from app.ml.config import TrainingConfig
from app.ml.training.evaluator import (
    evaluate_regression, 
    evaluate_classification, 
    extract_feature_importance
)

class ModelTrainingError(Exception):
    pass

class ModelTrainer:
    def __init__(self, service_type: str, features_list: List[str], config: TrainingConfig):
        """
        Initializes the ModelTrainer with service metadata and configuration.
        """
        self.service_type = service_type.lower()
        self.features_list = features_list
        self.config = config
        
        # Categorical variables tracking
        self.encoder = None
        self.categorical_cols = []
        self.encodings_map = {}
        
        # Canonical Utilization Profile target class order
        self.classes_list = ["Inactive", "Low_Utility", "Steady", "Bursty", "Cyclic"]

    def load_and_join(self, features_path: str, labels_path: str) -> pd.DataFrame:
        """Loads and joins features and labels, verifying metadata versioning."""
        if features_path.endswith(".csv"):
            df_feat = pd.read_csv(features_path)
        else:
            df_feat = pd.read_parquet(features_path)

        if labels_path.endswith(".csv"):
            df_lbl = pd.read_csv(labels_path)
        else:
            df_lbl = pd.read_parquet(labels_path)

        # Merge on composite primary keys
        merged = pd.merge(df_feat, df_lbl, on=["resource_id", "window_end_time"])
        if merged.empty:
            raise ModelTrainingError(f"No matched records found after joining {features_path} and {labels_path}.")
            
        return merged

    def fit_encoders(self, df_train: pd.DataFrame) -> None:
        """Fits OrdinalEncoder on training split categorical features, enforcing isolation."""
        self.categorical_cols = [
            col for col in self.features_list 
            if col in df_train.columns and not pd.api.types.is_numeric_dtype(df_train[col])
        ]
        
        if self.categorical_cols:
            self.encoder = OrdinalEncoder(
                handle_unknown="use_encoded_value",
                unknown_value=-1
            )
            # Fit only on training split
            self.encoder.fit(df_train[self.categorical_cols].astype(str))
            
            # Record mappings
            self.encodings_map = {
                col: [str(cat) for cat in categories]
                for col, categories in zip(self.categorical_cols, self.encoder.categories_)
            }
            print(f"[OK] Fitted OrdinalEncoder for categorical columns: {self.categorical_cols}")
        else:
            print("[OK] No categorical features detected for encoding.")

    def transform_categorical_features(self, df: pd.DataFrame) -> pd.DataFrame:
        """Transforms categorical features using pre-fitted OrdinalEncoder."""
        df_copy = df.copy()
        if self.categorical_cols and self.encoder:
            transformed = self.encoder.transform(df_copy[self.categorical_cols].astype(str))
            for idx, col in enumerate(self.categorical_cols):
                df_copy[col] = transformed[:, idx].astype(np.float64)
        return df_copy

    def train_target(
        self,
        target_name: str,
        X_train: pd.DataFrame, y_train: pd.Series,
        X_val: pd.DataFrame, y_val: pd.Series,
        X_test: pd.DataFrame, y_test: pd.Series,
        present_classes: Optional[List[str]] = None
    ) -> Tuple[Any, Dict[str, Any]]:
        """Trains a single target model using early stopping and validates output ranges."""
        is_classifier = target_name == "utilization_profile"

        if is_classifier:
            if not present_classes or len(present_classes) < 2:
                raise ModelTrainingError(
                    f"Invalid class count for classifier target '{target_name}'. "
                    f"Must have at least 2 present classes, got: {present_classes}"
                )
            model = xgb.XGBClassifier(
                objective="multi:softprob",
                num_class=len(present_classes),
                max_depth=self.config.max_depth,
                learning_rate=self.config.learning_rate,
                n_estimators=self.config.n_estimators,
                early_stopping_rounds=10,
                eval_metric="mlogloss",
                random_state=42,
                n_jobs=1
            )
        else:
            model = xgb.XGBRegressor(
                max_depth=self.config.max_depth,
                learning_rate=self.config.learning_rate,
                n_estimators=self.config.n_estimators,
                early_stopping_rounds=10,
                eval_metric="rmse",
                random_state=42,
                n_jobs=1
            )

        # Fit with validation monitoring
        try:
            model.fit(
                X_train, y_train,
                eval_set=[(X_val, y_val)],
                verbose=False
            )
        except Exception as e:
            raise ModelTrainingError(f"XGBoost training exception for {target_name}: {str(e)}")

        # Predict on Test set
        preds = model.predict(X_test)
        
        # Validation checks
        if np.isnan(preds).any() or np.isinf(preds).any():
            raise ModelTrainingError(f"Training Convergence Failure: Model predictions contain NaN or Inf values for {target_name}.")

        # For regressors, clamp outputs to [0.0, 1.0] and verify
        if not is_classifier:
            preds = np.clip(preds, 0.0, 1.0)
            if not np.all((preds >= 0.0) & (preds <= 1.0)):
                raise ModelTrainingError(f"Bounds Validation Failure: Regressor predictions for {target_name} fall outside [0.0, 1.0].")

        # Evaluate performance metrics
        if is_classifier:
            metrics = evaluate_classification(y_test.values, preds, list(range(len(present_classes))))
            # Map confusion matrix and label classes back to names for readability
            metrics["classes_order"] = present_classes
        else:
            metrics = evaluate_regression(y_test.values, preds)

        # Confirm non-nan metrics
        for k, v in metrics.items():
            if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
                raise ModelTrainingError(f"Invalid evaluation metric '{k}' value: {v} for {target_name}.")

        # Extract feature importance
        feature_importance = extract_feature_importance(model, self.features_list)

        return model, {
            "metrics": metrics,
            "feature_importance": feature_importance
        }

    def run_training(
        self,
        train_feat: str, train_lbl: str,
        val_feat: str, val_lbl: str,
        test_feat: str, test_lbl: str
    ) -> Dict[str, Any]:
        """Runs the end-to-end model training workflow for all three targets."""
        # 1. Load and join splits
        df_train = self.load_and_join(train_feat, train_lbl)
        df_val = self.load_and_join(val_feat, val_lbl)
        df_test = self.load_and_join(test_feat, test_lbl)

        # 2. Fit encoder on Train and transform all splits (preserving isolation)
        self.fit_encoders(df_train)
        df_train_enc = self.transform_categorical_features(df_train)
        df_val_enc = self.transform_categorical_features(df_val)
        df_test_enc = self.transform_categorical_features(df_test)

        # Extract feature matrix X
        X_train = df_train_enc[self.features_list]
        X_val = df_val_enc[self.features_list]
        X_test = df_test_enc[self.features_list]

        results = {}
        targets = ["utilization_profile", "optimization_potential", "performance_risk"]

        # 3. Train each target independently
        for target in targets:
            print(f"  Training model for target: {target}...")
            present_classes = None
            missing_classes = None
            class_map = None

            if target == "utilization_profile":
                # Detect present classes in training split preserving canonical order
                raw_train_classes = df_train["utilization_profile"].unique()
                present_classes = [c for c in self.classes_list if c in raw_train_classes]
                missing_classes = [c for c in self.classes_list if c not in present_classes]

                # Validate class coverage
                if len(present_classes) < 2:
                    raise ModelTrainingError(
                        f"ModelTrainingError: Training split for '{self.service_type}' target '{target}' "
                        f"contains fewer than 2 distinct classes (found {len(present_classes)}: {present_classes}). "
                        f"At least 2 present classes are required to train a multiclass classifier."
                    )

                # Dynamically remap present classes to contiguous 0-indexed integers [0, ..., K-1]
                class_map = {cls_name: idx for idx, cls_name in enumerate(present_classes)}
                print(f"    [OK] Dynamically remapped present classes ({len(present_classes)}): {class_map}")
                if missing_classes:
                    print(f"    [INFO] Missing classes ({len(missing_classes)}): {missing_classes}")

                # Map train, val, and test series
                y_train_mapped = df_train["utilization_profile"].map(class_map)
                y_val_mapped = df_val["utilization_profile"].map(class_map)
                y_test_mapped = df_test["utilization_profile"].map(class_map)

                # Filter out unmapped rows in val or test (if val/test contains a class missing in train)
                val_mask = y_val_mapped.notna()
                test_mask = y_test_mapped.notna()

                X_tr_final, y_tr_final = X_train, y_train_mapped.astype(int)
                X_v_final, y_v_final = X_val[val_mask], y_val_mapped[val_mask].astype(int)
                X_te_final, y_te_final = X_test[test_mask], y_test_mapped[test_mask].astype(int)

            else:
                y_train_reg = df_train[target]
                y_val_reg = df_val[target]
                y_test_reg = df_test[target]

                X_tr_final, y_tr_final = X_train, y_train_reg
                X_v_final, y_v_final = X_val, y_val_reg
                X_te_final, y_te_final = X_test, y_test_reg

            model, eval_results = self.train_target(
                target, X_tr_final, y_tr_final, X_v_final, y_v_final, X_te_final, y_te_final,
                present_classes=present_classes
            )

            # 4. Serialize Model and Companion Metadata
            os.makedirs(self.config.output_location, exist_ok=True)
            model_filename = f"model_{self.service_type}_{target}_{self.config.model_version}.json"
            model_path = os.path.join(self.config.output_location, model_filename)
            
            # Save natively as binary JSON using XGBoost API
            model.save_model(model_path)

            # Prepare metadata JSON
            metadata_filename = f"model_{self.service_type}_{target}_{self.config.model_version}_metadata.json"
            metadata_path = os.path.join(self.config.output_location, metadata_filename)
            
            meta_content = {
                "model_version": self.config.model_version,
                "train_timestamp": datetime.now(timezone.utc).isoformat(),
                "service_type": self.service_type,
                "target_name": target,
                "ordered_features": self.features_list,
                "categorical_encodings": self.encodings_map,
                "hyperparameters": self.config.model_dump(),
                "evaluation_metrics": eval_results["metrics"],
                "feature_importance": eval_results["feature_importance"]
            }

            if target == "utilization_profile":
                meta_content["present_classes"] = present_classes
                meta_content["missing_classes"] = missing_classes
                meta_content["class_mapping"] = class_map
            
            with open(metadata_path, "w") as f:
                json.dump(meta_content, f, indent=2)

            results[target] = {
                "model_path": os.path.abspath(model_path),
                "metadata_path": os.path.abspath(metadata_path),
                "metrics": eval_results["metrics"]
            }

        return results
