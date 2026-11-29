import numpy as np
from sklearn.metrics import mean_squared_error, mean_absolute_error, accuracy_score, precision_recall_fscore_support, confusion_matrix
from typing import List, Dict, Any

def evaluate_regression(y_true: np.ndarray, y_pred: np.ndarray) -> Dict[str, float]:
    """Computes regression evaluation metrics: MSE, RMSE, MAE."""
    mse = mean_squared_error(y_true, y_pred)
    rmse = np.sqrt(mse)
    mae = mean_absolute_error(y_true, y_pred)
    return {
        "mean_squared_error": float(mse),
        "root_mean_squared_error": float(rmse),
        "mean_absolute_error": float(mae)
    }

def evaluate_classification(y_true: np.ndarray, y_pred: np.ndarray, classes: List[str]) -> Dict[str, Any]:
    """Computes classification metrics: Accuracy, Precision, Recall, F1-Score, and Confusion Matrix."""
    acc = accuracy_score(y_true, y_pred)
    precision, recall, f1, _ = precision_recall_fscore_support(y_true, y_pred, average="macro", zero_division=0)
    
    # Calculate confusion matrix
    cm = confusion_matrix(y_true, y_pred, labels=classes)
    
    return {
        "accuracy": float(acc),
        "precision_macro": float(precision),
        "recall_macro": float(recall),
        "f1_score_macro": float(f1),
        "confusion_matrix": cm.tolist()
    }

def extract_feature_importance(model, feature_names: List[str]) -> Dict[str, float]:
    """Extracts gain-based feature importances from a trained XGBoost model."""
    try:
        booster = model.get_booster()
        importance = booster.get_score(importance_type="gain")
        
        importance_map = {}
        for k, v in importance.items():
            if k.startswith("f") and k[1:].isdigit():
                idx = int(k[1:])
                if idx < len(feature_names):
                    importance_map[feature_names[idx]] = float(v)
            else:
                importance_map[k] = float(v)
                
        # Fill features that didn't get used with 0.0
        for name in feature_names:
            if name not in importance_map:
                importance_map[name] = 0.0
                
        # Sort descending
        return dict(sorted(importance_map.items(), key=lambda item: item[1], reverse=True))
    except Exception as e:
        # Fallback to feature_importances_ if gain calculation fails
        if hasattr(model, "feature_importances_"):
            importances = model.feature_importances_
            importance_map = {feature_names[i]: float(importances[i]) for i in range(len(feature_names))}
            return dict(sorted(importance_map.items(), key=lambda item: item[1], reverse=True))
        return {name: 0.0 for name in feature_names}
