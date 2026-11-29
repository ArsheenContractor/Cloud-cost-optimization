import os
import sys
import json
import numpy as np
import pandas as pd
import xgboost as xgb

# Ensure parent directory is in python path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend")))

from app.ml.config import TrainingConfig
from app.ml.training.trainer import ModelTrainer

def run_demo():
    print("=== Sprint 8B.5 Model Training & Inference Demonstration ===")
    
    # 1. Setup paths
    output_dir = "./demo_models"
    os.makedirs(output_dir, exist_ok=True)
    
    config = TrainingConfig(
        max_depth=3,
        learning_rate=0.1,
        n_estimators=10,
        model_version="demo_1.0.0",
        output_location=output_dir
    )

    # 2. Setup mock files to run trainer
    # EC2 feature cols: cpu_util_mean, cpu_util_max, architecture
    features = ["cpu_util_mean", "cpu_util_max", "architecture"]
    
    train_feats = pd.DataFrame([
        {"resource_id": f"res-ec2-{i}", "window_end_time": "2026-07-15T00:00:00+00:00",
         "cpu_util_mean": 5.0 + i, "cpu_util_max": 10.0 + i, "architecture": "x86_64" if i % 2 == 0 else "arm64"}
        for i in range(15)
    ])
    train_labels = pd.DataFrame([
        {"resource_id": f"res-ec2-{i}", "window_end_time": "2026-07-15T00:00:00+00:00",
         "utilization_profile": "Inactive" if i < 5 else ("Low_Utility" if i < 10 else "Steady"),
         "optimization_potential": 0.85 if i < 5 else (0.50 if i < 10 else 0.05),
         "performance_risk": 0.01 if i < 10 else 0.75}
        for i in range(15)
    ])

    val_feats = train_feats.copy()
    val_labels = train_labels.copy()
    test_feats = train_feats.copy()
    test_labels = train_labels.copy()

    # Write files
    train_feat_path = os.path.join(output_dir, "train_feat.csv")
    train_lbl_path = os.path.join(output_dir, "train_lbl.csv")
    val_feat_path = os.path.join(output_dir, "val_feat.csv")
    val_lbl_path = os.path.join(output_dir, "val_lbl.csv")
    test_feat_path = os.path.join(output_dir, "test_feat.csv")
    test_lbl_path = os.path.join(output_dir, "test_lbl.csv")

    train_feats.to_csv(train_feat_path, index=False)
    train_labels.to_csv(train_lbl_path, index=False)
    val_feats.to_csv(val_feat_path, index=False)
    val_labels.to_csv(val_lbl_path, index=False)
    test_feats.to_csv(test_feat_path, index=False)
    test_labels.to_csv(test_lbl_path, index=False)

    # 3. Train Models
    trainer = ModelTrainer("ec2", features, config)
    trainer.run_training(
        train_feat_path, train_lbl_path,
        val_feat_path, val_lbl_path,
        test_feat_path, test_lbl_path
    )

    # 4. Display metadata for utilization_profile model
    meta_path = os.path.join(output_dir, "model_ec2_utilization_profile_demo_1.0.0_metadata.json")
    print("\n=== 1. COMPANION METADATA JSON (model_ec2_utilization_profile) ===")
    with open(meta_path, "r") as f:
        meta_data = json.load(f)
        print(json.dumps(meta_data, indent=2))

    # 5. Example Inference Flow using Saved Models
    print("\n=== 2. RUNNING EXAMPLE PREDICTION USING METADATA AND MODELS ===")
    
    # Mock input row
    input_row = {
        "cpu_util_mean": 12.5,
        "cpu_util_max": 24.0,
        "architecture": "x86_64"  # categorical feature
    }
    print(f"Input Feature Row: {input_row}")

    # Process features using metadata mapping to prevent mismatch
    ordered_features = meta_data["ordered_features"]
    categorical_encodings = meta_data["categorical_encodings"]
    
    # Process input dict copy before loading to dataframe
    processed_row = input_row.copy()
    for col, categories in categorical_encodings.items():
        val = processed_row[col]
        if val in categories:
            processed_row[col] = float(categories.index(val))
        else:
            processed_row[col] = -1.0
            
    df_input = pd.DataFrame([processed_row])
    
    # Cast encoded column to float64
    for col in categorical_encodings.keys():
        df_input[col] = df_input[col].astype(np.float64)

    # Align columns to exact training order
    X_input = df_input[ordered_features]
    print(f"Preprocessed Feature Array (Aligned):")
    print(X_input.to_string(index=False))

    # Load three models
    model_clf = xgb.XGBClassifier()
    model_clf.load_model(os.path.join(output_dir, "model_ec2_utilization_profile_demo_1.0.0.json"))

    model_opt = xgb.XGBRegressor()
    model_opt.load_model(os.path.join(output_dir, "model_ec2_optimization_potential_demo_1.0.0.json"))

    model_risk = xgb.XGBRegressor()
    model_risk.load_model(os.path.join(output_dir, "model_ec2_performance_risk_demo_1.0.0.json"))

    # Execute predictions
    # Classification
    clf_pred_idx = int(model_clf.predict(X_input)[0])
    classes_order = meta_data["evaluation_metrics"]["classes_order"]
    predicted_profile = classes_order[clf_pred_idx]

    # Regressions
    predicted_potential = float(np.clip(model_opt.predict(X_input)[0], 0.0, 1.0))
    predicted_risk = float(np.clip(model_risk.predict(X_input)[0], 0.0, 1.0))

    print("\n--- PREDICTION OUTPUTS ---")
    print(f"Predicted Utilization Profile : {predicted_profile}")
    print(f"Predicted Optimization Potential: {predicted_potential:.4f} ({predicted_potential * 100:.1f}% savings)")
    print(f"Predicted Performance Risk    : {predicted_risk:.4f} ({predicted_risk * 100:.1f}% bottleneck risk)")

    # Clean up
    import shutil
    shutil.rmtree(output_dir, ignore_errors=True)

if __name__ == "__main__":
    run_demo()
