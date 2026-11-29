from typing import List, Dict, Any, Optional
from datetime import datetime

def generate_resource_analytics_reasoning(
    metrics: list,
    resource_type: str,
    state: str,
    idle_prob: float,
    cpu_forecast: list,
    anomalies: list,
    base_monthly_cost: float,
    predicted_monthly_cost: float,
    active_ratio: float
) -> dict:
    """
    Generates deterministic, factual AI reasoning for a specific cloud resource
    based strictly on computed analytics (idle probability, linear forecasts,
    Z-score anomalies, active ratio, and telemetry window).
    """
    # 1. Observation Window Maturity Check
    if metrics:
        unique_timestamps = set(m.timestamp for m in metrics if hasattr(m, "timestamp"))
        obs_hours = len(unique_timestamps) if unique_timestamps else len(metrics)
    else:
        obs_hours = 0

    is_provisional = obs_hours < 12
    obs_status = (
        f"Provisional ({obs_hours} hours of telemetry collected; platform baseline threshold is 12h)"
        if is_provisional
        else f"Established ({obs_hours} hours of telemetry collected)"
    )

    # 2. Resource Stopped Handling
    if state.lower() in ["stopped", "terminated", "deleted"]:
        return {
            "overall_assessment": f"Resource is currently in a '{state.lower()}' state with zero active compute consumption.",
            "summary": f"Resource is currently {state.lower()}; idle probability is 100.00% with no continuous execution charges.",
            "observation_status": obs_status,
            "is_provisional": is_provisional,
            "idle_analysis": f"Resource state is {state.lower()}. Telemetry points report no active workload execution.",
            "trend_analysis": "Forecast trend is flat line at 0.00 due to non-running resource state.",
            "risk_analysis": "Zero operational performance risk while resource remains stopped/inactive.",
            "cost_analysis": f"Predicted monthly cost is $0.00 compared to continuous execution baseline of ${base_monthly_cost:.2f}."
        }

    # 3. Forecast Trend Calculation
    if len(cpu_forecast) >= 2:
        first_val = cpu_forecast[0].get("cpu_predicted", 0.0)
        last_val = cpu_forecast[-1].get("cpu_predicted", 0.0)
        delta = last_val - first_val
        slope_per_hour = delta / max(1, len(cpu_forecast) - 1)

        metric_noun = "invocation" if resource_type == "lambda" else ("storage" if resource_type == "s3" else "CPU")
        metric_unit = " req" if resource_type == "lambda" else (" MB" if resource_type == "s3" else "%")
        if delta > 1.5:
            trend_desc = f"increasing {metric_noun} demand with a positive slope (+{slope_per_hour:.2f}{metric_unit} per hour)"
        elif delta < -1.5:
            trend_desc = f"declining {metric_noun} demand with a negative slope ({slope_per_hour:.2f}{metric_unit} per hour)"
        else:
            trend_desc = f"stable {metric_noun} trajectory with minimal slope ({slope_per_hour:+.2f}{metric_unit} per hour)"
    else:
        trend_desc = "insufficient forecast telemetry to compute linear slope trend"

    # 4. Anomaly Risk Calculation
    anomaly_count = len(anomalies)
    spike_count = len([a for a in anomalies if a.get("type") == "Spike"])
    drop_count = len([a for a in anomalies if a.get("type") == "Drop"])
    anomaly_metric_name = "invocation" if resource_type == "lambda" else ("storage size" if resource_type == "s3" else "CPU utilization")

    if anomaly_count == 0:
        risk_desc = f"Low operational performance risk; 0 statistical anomalies detected in the last {obs_hours}h."
    elif spike_count > 0:
        risk_desc = f"Elevated performance risk; {spike_count} {anomaly_metric_name} spike anomalies (|Z| > 2.0) detected in the last {obs_hours}h."
    else:
        risk_desc = f"Moderate risk; {drop_count} {anomaly_metric_name} drop anomalies (|Z| > 2.0) detected in the last {obs_hours}h."

    # 5. Cost Variance Calculation
    if base_monthly_cost > 0:
        savings_percent = max(0.0, ((base_monthly_cost - predicted_monthly_cost) / base_monthly_cost) * 100.0)
        cost_desc = (
            f"Predicted monthly cost (${predicted_monthly_cost:.2f}) represents a {savings_percent:.2f}% variance "
            f"from baseline continuous execution (${base_monthly_cost:.2f}) based on an active workload ratio of {active_ratio * 100.0:.2f}%."
        )
    else:
        cost_desc = f"Predicted monthly cost is ${predicted_monthly_cost:.2f} based on workload usage pattern."

    # 6. Synthesize Overall Assessment & Detailed Summaries
    if is_provisional:
        overall_assessment = (
            f"[Provisional Telemetry] Observation window is limited ({obs_hours}h collected); "
            f"preliminary idle probability is {idle_prob:.1f}% with {anomaly_count} anomalies detected."
        )
        summary = f"[Provisional - {obs_hours}h Window] Preliminary idle probability is {idle_prob:.2f}% based on limited observation history."
        idle_analysis = f"Provisional telemetry indicates idle probability of {idle_prob:.2f}% over a limited {obs_hours}h window."
        trend_analysis = f"Forecast trend calculation is provisional due to limited observation history (< 12 hours)."
    elif idle_prob >= 70.0:
        variance_ratio = ((base_monthly_cost - predicted_monthly_cost) / base_monthly_cost * 100.0) if base_monthly_cost > 0 else 0.0
        overall_assessment = (
            f"Sustained underutilization observed over {obs_hours}h with low performance risk "
            f"and {variance_ratio:.1f}% projected cost variance."
        )
        summary = f"High idle probability ({idle_prob:.2f}%) with {trend_desc} over a {obs_hours}h observation window."
        idle_analysis = f"Resource exhibits sustained low utilization across {idle_prob:.2f}% of recent telemetry intervals."
        trend_analysis = f"Linear regression forecast indicates continued underutilization with {trend_desc}."
    elif idle_prob <= 30.0 or anomaly_count > 0:
        overall_assessment = (
            f"Active workload execution with {anomaly_count} detected anomalies and "
            f"{idle_prob:.1f}% idle probability over {obs_hours}h observation window."
        )
        summary = f"Active workload (idle probability {idle_prob:.2f}%) with {anomaly_count} detected statistical anomalies."
        idle_analysis = f"Resource maintains active utilization across {100.0 - idle_prob:.2f}% of recent telemetry intervals."
        trend_analysis = f"Linear regression forecast indicates {trend_desc} over the upcoming 4-hour window."
    else:
        overall_assessment = (
            f"Moderate workload activity with {idle_prob:.1f}% idle probability and "
            f"stable utilization across {obs_hours}h telemetry window."
        )
        summary = f"Moderate workload activity (idle probability {idle_prob:.2f}%) over a {obs_hours}h observation window."
        idle_analysis = f"Resource displays moderate utilization with an idle probability of {idle_prob:.2f}%."
        trend_analysis = f"Linear regression forecast indicates {trend_desc} over the upcoming 4-hour window."

    return {
        "overall_assessment": overall_assessment,
        "summary": summary,
        "observation_status": obs_status,
        "is_provisional": is_provisional,
        "idle_analysis": idle_analysis,
        "trend_analysis": trend_analysis,
        "risk_analysis": risk_desc,
        "cost_analysis": cost_desc
    }

def generate_system_analytics_reasoning(
    total_instances: int,
    running_instances: int,
    load_distribution: dict,
    total_anomalies: int
) -> dict:
    """
    Generates deterministic system-wide AI analytics reasoning summarizing infrastructure
    load distribution and anomaly frequency over the past 24 hours.
    """
    stopped_instances = total_instances - running_instances
    running_percent = (running_instances / total_instances * 100.0) if total_instances > 0 else 0.0

    total_metrics = sum(load_distribution.values())
    low_count = load_distribution.get("Low", 0)
    mod_count = load_distribution.get("Moderate", 0)
    high_count = load_distribution.get("High", 0)

    low_pct = (low_count / total_metrics * 100.0) if total_metrics > 0 else 0.0
    mod_pct = (mod_count / total_metrics * 100.0) if total_metrics > 0 else 0.0
    high_pct = (high_count / total_metrics * 100.0) if total_metrics > 0 else 0.0

    overall_assessment = (
        f"Infrastructure telemetry across {total_instances} resources shows {running_percent:.1f}% active instances "
        f"with {low_pct:.1f}% low-load metrics distribution and {total_anomalies} detected anomalies."
    )

    summary = (
        f"System telemetry evaluates {total_instances} total instances ({running_instances} running, {stopped_instances} stopped). "
        f"Metrics distribution is {low_pct:.1f}% Low, {mod_pct:.1f}% Moderate, and {high_pct:.1f}% High load."
    )

    utilization_overview = (
        f"Over the last 24h, load categories across all telemetry points registered as "
        f"{low_pct:.2f}% Low ({low_count}), {mod_pct:.2f}% Moderate ({mod_count}), and {high_pct:.2f}% High ({high_count})."
    )

    anomaly_overview = (
        f"A total of {total_anomalies} statistical anomalies (|Z| > 2.0) were flagged across monitored resources in the last 24h window."
    )

    return {
        "overall_assessment": overall_assessment,
        "summary": summary,
        "utilization_overview": utilization_overview,
        "anomaly_overview": anomaly_overview
    }
