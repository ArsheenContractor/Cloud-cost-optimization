import os
import json
from typing import Dict, Any, Tuple

class EvaluationReporter:
    def __init__(self, output_dir: str):
        self.output_dir = output_dir

    def export_reports(self, data: Dict[str, Any]) -> Tuple[str, str]:
        """
        Saves target-specific evaluation results as JSON and Markdown.
        """
        os.makedirs(self.output_dir, exist_ok=True)
        service = data["service_type"]
        target = data["target_name"]

        json_filename = f"evaluation_{service}_{target}.json"
        md_filename = f"evaluation_{service}_{target}.md"

        json_path = os.path.join(self.output_dir, json_filename)
        md_path = os.path.join(self.output_dir, md_filename)

        # 1. Save JSON
        with open(json_path, "w") as f:
            json.dump(data, f, indent=2)

        # 2. Save MD
        md_content = self.generate_markdown(data)
        with open(md_path, "w", encoding="utf-8") as f:
            f.write(md_content)

        return os.path.abspath(json_path), os.path.abspath(md_path)

    def generate_markdown(self, data: Dict[str, Any]) -> str:
        """Constructs a premium Markdown summary report for model performance."""
        status = data.get("readiness_status", "FAIL")
        service = data["service_type"]
        target = data["target_name"]

        # Alert header
        if status == "PASS":
            alert_header = "> [!NOTE]\n> **MODEL READINESS: PASS**\n> The model satisfies all performance thresholds and generalizes stably."
        elif status == "PASS_WITH_WARNINGS":
            alert_header = "> [!WARNING]\n> **MODEL READINESS: PASS WITH WARNINGS**\n> The model meets thresholds, but flags non-blocking generalization warnings (overfitting/underfitting)."
        else:
            alert_header = "> [!CAUTION]\n> **MODEL READINESS: FAIL**\n> The model failed to meet baseline performance thresholds. Production deployment blocked."

        failures_list = "\n".join([f"*   **[FAIL]** {f}" for f in data.get("failures", [])])
        warnings_list = "\n".join([f"*   **[WARN]** {w}" for w in data.get("warnings", [])])

        if not failures_list:
            failures_list = "*   No performance failures detected."
        if not warnings_list:
            warnings_list = "*   No generalization warnings detected."

        is_classifier = target == "utilization_profile"

        # Generalization comparison table
        splits = ["train", "validation", "test"]
        metrics_table_rows = []
        
        if is_classifier:
            metrics_table_rows.append("| Split | Accuracy | F1-Score (Macro) | ROC-AUC |")
            metrics_table_rows.append("| :--- | :--- | :--- | :--- |")
            for sp in splits:
                m = data["metrics"][sp]
                auc_val = f"{m['roc_auc']:.4f}" if isinstance(m.get("roc_auc"), float) else str(m.get("roc_auc", "N/A"))
                metrics_table_rows.append(f"| {sp.upper()} | {m['accuracy']:.4f} | {m['f1_score_macro']:.4f} | {auc_val} |")
        else:
            metrics_table_rows.append("| Split | RMSE | MAE | R² Score |")
            metrics_table_rows.append("| :--- | :--- | :--- | :--- |")
            for sp in splits:
                m = data["metrics"][sp]
                r2_val = m['r2_score']
                r2_display = f"{r2_val:.4f}" if r2_val >= -1.0 else "Extremely Poor Fit (< -1.0)"
                metrics_table_rows.append(f"| {sp.upper()} | {m['root_mean_squared_error']:.4f} | {m['mean_absolute_error']:.4f} | {r2_display} |")
        
        metrics_table = "\n".join(metrics_table_rows)

        # Confusion Matrix Table (Classification Only)
        cm_section = ""
        if is_classifier:
            cm = data["metrics"]["test"].get("confusion_matrix", [])
            classes = data["model_metadata"]["evaluation_metrics"]["classes_order"]
            
            cm_headers = ["| Actual \\ Pred | " + " | ".join(classes) + " |"]
            cm_alignments = ["|" + " :--- |" * (len(classes) + 1)]
            cm_rows = []
            for idx, row in enumerate(cm):
                cm_rows.append(f"| {classes[idx]} | " + " | ".join(map(str, row)) + " |")
                
            cm_table = "\n".join(cm_headers + cm_alignments + cm_rows)
            cm_section = f"### Test Split Confusion Matrix\n{cm_table}\n"

        # Static Feature Importance (from training metadata)
        importance_map = data["model_metadata"].get("feature_importance", {})
        importance_rows = ["| Feature | Gain Score |"]
        importance_rows.append("| :--- | :--- |")
        for k, v in list(importance_map.items())[:10]:  # Show top 10
            importance_rows.append(f"| {k} | {v:.4f} |")
        importance_table = "\n".join(importance_rows)

        md = f"""# Model Performance & Evaluation Report - AWS {service.upper()} ({target.upper()})

This report provides the offline evaluation, threshold auditing, and generalization analysis for the model.

---

## 1. Executive Summary

{alert_header}

---

## 2. Threshold Audit Details

### Performance Failures
{failures_list}

### Generalization Warnings
{warnings_list}

---

## 3. Generalization Performance across Splits
{metrics_table}

---

## 4. Model Context & Metadata
*   **Model Version:** {data.get('model_version')}
*   **Evaluation Timestamp:** {data.get('evaluation_timestamp')}
*   **Training Timestamp:** {data.get('model_metadata', {}).get('train_timestamp')}

{cm_section}
---

## 5. Top Feature Importances (Gain-based, pre-computed in Sprint 8B.5)
{importance_table}
"""
        return md

    def export_summary(self, summary_data: Dict[str, Any]) -> str:
        """Saves the consolidated summary JSON containing the status of all evaluated models."""
        os.makedirs(self.output_dir, exist_ok=True)
        summary_path = os.path.join(self.output_dir, "evaluation_summary.json")
        with open(summary_path, "w") as f:
            json.dump(summary_data, f, indent=2)
        return os.path.abspath(summary_path)
