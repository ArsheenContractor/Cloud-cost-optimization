import os
import json
from typing import Dict, Any, Tuple

class ExplanationReporter:
    def __init__(self, output_dir: str):
        self.output_dir = output_dir

    def export_reports(self, data: Dict[str, Any]) -> Tuple[str, str]:
        """
        Saves target-specific explanation results as JSON and Markdown.
        """
        os.makedirs(self.output_dir, exist_ok=True)
        service = data["service_type"]
        target = data["target_name"]

        json_filename = f"explanation_{service}_{target}.json"
        md_filename = f"explanation_{service}_{target}.md"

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
        """Constructs a premium Markdown summary report for model explainability."""
        service = data["service_type"]
        target = data["target_name"]
        model_version = data["model_version"]

        is_classifier = target == "utilization_profile"

        # Global feature importance table
        global_importance = data.get("global_feature_importance", {})
        importance_rows = ["| Feature Name | Mean Absolute SHAP Value |"]
        importance_rows.append("| :--- | :--- |")
        for feat, val in global_importance.items():
            importance_rows.append(f"| {feat} | {val:.6f} |")
        global_importance_table = "\n".join(importance_rows)

        # Local explanations summary (Show top 3 samples for readability)
        local_samples = data.get("local_explanations", [])[:3]
        local_sections = []

        for idx, sample in enumerate(local_samples):
            res_id = sample["resource_id"]
            win_end = sample["window_end_time"]
            base_val = sample["base_value"]
            pred_info = sample["prediction_info"]

            # Prediction details formatting
            if is_classifier:
                pred_details = (
                    f"*   **Predicted Class:** {pred_info['predicted_class_name']} (Index {pred_info['predicted_class_index']})\n"
                    f"*   **Classification Confidence Score:** {pred_info['confidence_score']:.4f}\n"
                    f"*   **Reconstructed Margin Prediction (sum):** {pred_info['reconstructed_prediction_margin']:.4f}"
                )
            else:
                ref = pred_info.get("evaluation_reference", {})
                pred_details = (
                    f"*   **Predicted Value:** {pred_info['predicted_value']:.4f}\n"
                    f"*   **Reconstructed Prediction (sum):** {pred_info['reconstructed_prediction']:.4f}\n"
                    f"*   **Evaluation Error Reference:** MAE = {ref.get('mae', 0.0):.4f}, RMSE = {ref.get('rmse', 0.0):.4f}"
                )

            # Format top positive drivers table
            pos_rows = ["| Feature Name | Actual Value | SHAP Contribution |"]
            pos_rows.append("| :--- | :--- | :--- |")
            for c in sample.get("top_positive_contributors", [])[:5]: # Show top 5
                pos_rows.append(f"| {c['feature_name']} | {c['actual_value']} | +{c['shap_contribution']:.6f} |")
            pos_table = "\n".join(pos_rows)

            # Format top negative drivers table
            neg_rows = ["| Feature Name | Actual Value | SHAP Contribution |"]
            neg_rows.append("| :--- | :--- | :--- |")
            for c in sample.get("top_negative_contributors", [])[:5]: # Show top 5
                neg_rows.append(f"| {c['feature_name']} | {c['actual_value']} | {c['shap_contribution']:.6f} |")
            neg_table = "\n".join(neg_rows)

            sample_md = f"""### Sample {idx + 1}: Resource `{res_id}` (Window End: `{win_end}`)

#### Prediction Summary
*   **SHAP Expected/Base Value:** {base_val:.6f}
{pred_details}

#### Top Positive Contributors (Drove Prediction Up)
{pos_table}

#### Top Negative Contributors (Pulled Prediction Down)
{neg_table}
"""
            local_sections.append(sample_md)

        local_walkthroughs = "\n\n".join(local_sections)

        md = f"""# Model Explainability Report - AWS {service.upper()} ({target.upper()})

This report provides the global feature importances and sample local prediction breakdowns calculated using SHAP (SHapley Additive exPlanations) for the trained model.

---

## 1. Global Feature Importance (Test Split)

The following table lists the mean absolute SHAP value for each feature across all samples in the test split, sorted in descending order of impact.

{global_importance_table}

---

## 2. Local Prediction Breakdowns (Sample Walkthroughs)

This section traces sample test split predictions, displaying the SHAP baseline expected value, the final prediction, and the top features driving the output.

{local_walkthroughs}

---

## 3. Pipeline Context & Metadata
*   **Model Version:** {model_version}
*   **Explainability Toolkit:** SHAP (TreeExplainer)
*   **Status:** Offline Explanation Pipeline Complete
"""
        return md
