from typing import List, Dict, Any, Tuple
from app.ml.config import QualityConfig

class ReadinessEvaluator:
    def __init__(self, config: QualityConfig):
        self.config = config

    def evaluate(
        self,
        structural_audit: Dict[str, Any],
        missingness_audit: Dict[str, Any],
        duplicates_audit: Dict[str, Any],
        labels_audit: Dict[str, Any],
        correlation_warnings: List[Dict[str, Any]],
        drift_warnings: List[Dict[str, Any]],
        split_leakage_detected: bool
    ) -> Tuple[str, List[str], List[str]]:
        """
        Evaluates dataset metrics against objective rules and returns the readiness status
        (PASS, PASS_WITH_WARNINGS, FAIL) with detailed failures and warnings.
        """
        status = "PASS"
        failures = []
        warnings = []

        # 1. Structural Integrity Check
        joined_count = structural_audit.get("joined_rows", 0)
        labels_total = structural_audit.get("labels_total_rows", 0)
        if joined_count != labels_total:
            failures.append(
                f"Structural Integrity Failure: Joined row count ({joined_count}) "
                f"does not match labels row count ({labels_total})."
            )

        # 2. Telemetry Bounds Check
        opt_oob = labels_audit.get("optimization_potential", {}).get("out_of_bounds_count", 0)
        risk_oob = labels_audit.get("performance_risk", {}).get("out_of_bounds_count", 0)
        if opt_oob > 0:
            failures.append(f"Telemetry Bounds Failure: {opt_oob} optimization potential samples fall outside [0.0, 1.0].")
        if risk_oob > 0:
            failures.append(f"Telemetry Bounds Failure: {risk_oob} performance risk samples fall outside [0.0, 1.0].")

        # 3. Split isolation check
        if split_leakage_detected:
            failures.append("Temporal Leakage Failure: Resource IDs or timestamps leak across training, validation, or test partitions.")

        # 4. Authorized Missingness Check
        unauth_nans = missingness_audit.get("unauthorized_nans", [])
        if unauth_nans:
            failures.append(f"Authorized Missingness Failure: NaNs present without indicator column flags in features: {unauth_nans}.")

        # 5. Sample Sufficiency Check
        if joined_count < self.config.min_sample_count:
            failures.append(
                f"Sample Sufficiency Failure: Row count ({joined_count}) "
                f"falls below the required minimum of {self.config.min_sample_count}."
            )

        # 6. Class Feasibility Check (Utilization Profile must have > 1 class)
        profile_classes = list(labels_audit.get("utilization_profile", {}).get("counts", {}).keys())
        if len(profile_classes) <= 1:
            failures.append(
                f"Class Feasibility Failure: Utilization profile contains only {len(profile_classes)} active class(es). "
                f"Supervised classification requires at least 2 distinct classes."
            )

        # Evaluate Warnings
        # 7. Class Imbalance check
        profile_ratios = labels_audit.get("utilization_profile", {}).get("ratios_pct", {})
        for cls, pct in profile_ratios.items():
            if pct < 5.0:
                warnings.append(f"Severe Class Imbalance: Profile class '{cls}' represents only {pct:.2f}% of samples.")

        # 8. High Correlation check
        if correlation_warnings:
            warnings.append(f"Collinearity Warning: {len(correlation_warnings)} feature pairs exceed the correlation threshold of {self.config.correlation_threshold}.")

        # 9. Distribution Drift check (Lightweight heuristic warning)
        if drift_warnings:
            warnings.append(
                f"Lightweight Heuristic Drift Warning: {len(drift_warnings)} features exhibit relative drift "
                f"across splits exceeding the configured limit of {self.config.max_drift_threshold}."
            )

        # 10. Indicator Inconsistency warnings
        inconsistencies = missingness_audit.get("indicator_inconsistencies", [])
        if inconsistencies:
            warnings.append(f"Missingness Indicator Inconsistency: {len(inconsistencies)} features have mismatching is_missing flags.")

        # Determine overall status
        if failures:
            status = "FAIL"
        elif warnings:
            status = "PASS_WITH_WARNINGS"
        else:
            status = "PASS"

        return status, failures, warnings
