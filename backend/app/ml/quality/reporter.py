import os
import json
from typing import List, Dict, Any, Tuple

class QualityReporter:
    def __init__(self, service_type: str, output_dir: str):
        self.service_type = service_type
        self.output_dir = output_dir

    def export_reports(self, report_data: Dict[str, Any], split: str) -> Tuple[str, str]:
        """
        Writes the JSON report and Markdown report files to the output directory.
        """
        os.makedirs(self.output_dir, exist_ok=True)
        
        json_filename = f"dataset_quality_{self.service_type}_{split}_report.json"
        md_filename = f"dataset_quality_{self.service_type}_{split}_report.md"
        
        json_path = os.path.join(self.output_dir, json_filename)
        md_path = os.path.join(self.output_dir, md_filename)
        
        # 1. Export JSON
        with open(json_path, "w") as f:
            json.dump(report_data, f, indent=2)

        # 2. Generate and Export Markdown
        md_content = self.generate_markdown(report_data, split)
        with open(md_path, "w", encoding="utf-8") as f:
            f.write(md_content)

        return os.path.abspath(json_path), os.path.abspath(md_path)

    def generate_markdown(self, data: Dict[str, Any], split: str) -> str:
        """Constructs a premium Markdown report detailing validation outputs."""
        status = data.get("readiness_status", "FAIL")
        
        # Select Alert Type based on status
        if status == "PASS":
            alert_header = "> [!NOTE]\n> **TRAINING READINESS: PASS**\n> The dataset satisfies all structural, value range, and distribution drift checks."
        elif status == "PASS_WITH_WARNINGS":
            alert_header = "> [!WARNING]\n> **TRAINING READINESS: PASS WITH WARNINGS**\n> The dataset is structurally sound and satisfies base limits, but contains non-blocking warnings (e.g. collinearity, skew, drift)."
        else:
            alert_header = "> [!CAUTION]\n> **TRAINING READINESS: FAIL**\n> The dataset contains blocking failures. Training cannot proceed until these issues are resolved."

        failures_list = "\n".join([f"*   **[FAIL]** {f}" for f in data.get("failures", [])])
        warnings_list = "\n".join([f"*   **[WARN]** {w}" for w in data.get("warnings", [])])

        if not failures_list:
            failures_list = "*   No blocking failures detected."
        if not warnings_list:
            warnings_list = "*   No warnings detected."

        # Utilization Profile counts table
        util_counts = data.get("labels_audit", {}).get("utilization_profile", {}).get("counts", {})
        util_pcts = data.get("labels_audit", {}).get("utilization_profile", {}).get("ratios_pct", {})
        
        util_table_rows = []
        for cls in util_counts.keys():
            util_table_rows.append(f"| {cls} | {util_counts[cls]} | {util_pcts.get(cls, 0.0):.2f}% |")
        util_table = "\n".join(util_table_rows)

        # Correlations warnings table
        corr_rows = []
        for c in data.get("correlation_warnings", []):
            corr_rows.append(f"| {c['feature1']} | {c['feature2']} | {c['correlation']} |")
        corr_table = "\n".join(corr_rows) if corr_rows else "| - | - | - |"

        # Drift warnings table
        drift_rows = []
        for d in data.get("drift_warnings", []):
            drift_rows.append(f"| {d['feature']} | {d['train_mean']} | {d['test_mean']} | {d['relative_drift']} |")
        drift_table = "\n".join(drift_rows) if drift_rows else "| - | - | - | - |"

        md = f"""# Dataset Quality & Training Readiness Report - AWS {self.service_type.upper()} ({split.upper()})

This report provides the offline validation and audit results for the {self.service_type.upper()} feature and label datasets.

---

## 1. Executive Summary

{alert_header}

---

## 2. Programmatic Audit Findings

### Blocking Failures
{failures_list}

### General Warnings
{warnings_list}

---

## 3. Structural Integrity & Splits
*   **Total Labeled Samples:** {data.get('structural_audit', {}).get('joined_rows', 0)}
*   **Total Feature Rows (Initial):** {data.get('structural_audit', {}).get('features_total_rows', 0)}
*   **Excluded Samples (Insufficient Telemetry):** {data.get('structural_audit', {}).get('excluded_samples_count', 0)}
*   **Duplicates Found:** {data.get('duplicates_audit', {}).get('duplicate_resource_window_keys', 0)}

---

## 4. Label Distributions

### Utilization Profile (Categorical Classifier Target)
| Class | Sample Count | Ratio (%) |
| :--- | :--- | :--- |
{util_table}

### Optimization Potential (Continuous Opportunity Delta)
*   **Mean:** {data.get('labels_audit', {}).get('optimization_potential', {}).get('stats', {}).get('mean', 0.0):.4f}
*   **Median:** {data.get('labels_audit', {}).get('optimization_potential', {}).get('stats', {}).get('median', 0.0):.4f}
*   **Max:** {data.get('labels_audit', {}).get('optimization_potential', {}).get('stats', {}).get('max', 0.0):.4f}
*   **Std Dev:** {data.get('labels_audit', {}).get('optimization_potential', {}).get('stats', {}).get('std', 0.0):.4f}

### Performance Risk (Weakest-Link Bottleneck Risk)
*   **Mean:** {data.get('labels_audit', {}).get('performance_risk', {}).get('stats', {}).get('mean', 0.0):.4f}
*   **Median:** {data.get('labels_audit', {}).get('performance_risk', {}).get('stats', {}).get('median', 0.0):.4f}
*   **Max:** {data.get('labels_audit', {}).get('performance_risk', {}).get('stats', {}).get('max', 0.0):.4f}
*   **Std Dev:** {data.get('labels_audit', {}).get('performance_risk', {}).get('stats', {}).get('std', 0.0):.4f}

---

## 5. Collinearity Warnings (Threshold: {data.get('config', {}).get('correlation_threshold', 0.85)})
| Feature 1 | Feature 2 | Correlation |
| :--- | :--- | :--- |
{corr_table}

---

## 6. Lightweight Heuristic Drift Warnings (Threshold: {data.get('config', {}).get('max_drift_threshold', 0.15)})
| Feature | Train Mean | Test/Val Mean | Relative Drift |
| :--- | :--- | :--- | :--- |
{drift_table}
"""
        return md
