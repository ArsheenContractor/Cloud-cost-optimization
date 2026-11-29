import math
from datetime import datetime, timedelta, timezone
from typing import List, Dict, Any
from app.models import EC2Instance, ProcessedMetric, TelemetryMetric

# AWS Hourly Pricing Mapping
INSTANCE_PRICING = {
    "t3.micro": 0.0104,
    "t3.medium": 0.0416,
    "m5.large": 0.0960,
    "c6g.xlarge": 0.1360,
    "r5.2xlarge": 0.5040
}
DEFAULT_HOURLY_RATE = 0.0500

def get_hourly_rate(instance_type: str) -> float:
    return INSTANCE_PRICING.get(instance_type.lower(), DEFAULT_HOURLY_RATE)

def detect_metric_anomalies(metrics: list, attr_name: str, instance_id: str, label: str) -> list:
    """
    Identifies metric utilization anomalies using a Z-score statistical model.
    An anomaly is flagged if |Z| > 2.0.
    """
    anomalies = []
    if len(metrics) < 3:
        return anomalies

    # Filter out None values
    cpu_values = [getattr(m, attr_name) for m in metrics if getattr(m, attr_name) is not None]
    if len(cpu_values) < 3:
        return anomalies
        
    mean_cpu = sum(cpu_values) / len(cpu_values)
    variance = sum((x - mean_cpu) ** 2 for x in cpu_values) / len(cpu_values)
    std_dev = math.sqrt(variance)
    if std_dev < 1.0:
        std_dev = 1.0  # Avoid division by zero

    for m in metrics:
        val = getattr(m, attr_name)
        if val is None:
            continue
        z_score = (val - mean_cpu) / std_dev
        if abs(z_score) > 2.0:
            anomalies.append({
                "id": m.id,
                "instance_id": instance_id,
                "timestamp": m.timestamp,
                "cpu_utilization": round(val, 2),  # Maintain standard key name for UI compatibility
                "mean_cpu": round(mean_cpu, 2),
                "std_dev": round(std_dev, 2),
                "z_score": round(z_score, 2),
                "type": "Spike" if z_score > 0 else "Drop",
                "metric_label": label
            })
    return anomalies

def predict_idle_probability(metrics: list) -> float:
    """
    Predicts the probability (0.0 to 100.0) that the resource will be idle/inactive/unused
    using an exponential time-decay weighting model. Newer logs weight higher.
    """
    if not metrics:
        return 0.0

    now = datetime.now(timezone.utc)
    decay_lambda = 0.05
    
    weighted_idle_sum = 0.0
    total_weight = 0.0

    for m in metrics:
        if m.timestamp.tzinfo is None:
            ts = m.timestamp.replace(tzinfo=timezone.utc)
        else:
            ts = m.timestamp
            
        age_seconds = (now - ts).total_seconds()
        age_hours = max(0.0, age_seconds / 3600.0)
        
        weight = math.exp(-decay_lambda * age_hours)
        idle_val = 1.0 if getattr(m, "is_idle", False) else 0.0
        
        weighted_idle_sum += idle_val * weight
        total_weight += weight

    if total_weight == 0.0:
        return 0.0

    probability = (weighted_idle_sum / total_weight) * 100.0
    return round(probability, 2)

def forecast_metric_values(metrics: list, attr_name: str, hours_ahead: int = 4) -> list:
    """
    Forecasts a metric for the next few hours using linear regression
    fit over the last available telemetry points.
    """
    forecast = []
    if not metrics:
        return forecast

    # Order metrics by timestamp ascending
    sorted_metrics = sorted(metrics, key=lambda x: x.timestamp)
    # Take last 6 points
    trend_points = sorted_metrics[-6:]
    n = len(trend_points)

    if n < 2:
        last_val = getattr(sorted_metrics[-1], attr_name) if getattr(sorted_metrics[-1], attr_name) is not None else 0.0
        now = datetime.now(timezone.utc)
        for hour in range(1, hours_ahead + 1):
            forecast.append({
                "timestamp": now + timedelta(hours=hour),
                "cpu_predicted": round(last_val, 2)
            })
        return forecast

    x = list(range(1, n + 1))
    y = [getattr(m, attr_name) if getattr(m, attr_name) is not None else 0.0 for m in trend_points]

    sum_x = sum(x)
    sum_y = sum(y)
    sum_xx = sum(val ** 2 for val in x)
    sum_xy = sum(x[i] * y[i] for i in range(n))

    denom = n * sum_xx - (sum_x ** 2)
    if denom == 0:
        slope = 0.0
        intercept = sum_y / n
    else:
        slope = (n * sum_xy - sum_x * sum_y) / denom
        intercept = (sum_y - slope * sum_x) / n

    latest_ts = sorted_metrics[-1].timestamp
    if latest_ts.tzinfo is None:
        latest_ts = latest_ts.replace(tzinfo=timezone.utc)
        
    for future_idx in range(1, hours_ahead + 1):
        predicted = slope * (n + future_idx) + intercept
        predicted = max(0.0, predicted) # Clamp to positive
        forecast.append({
            "timestamp": latest_ts + timedelta(hours=future_idx),
            "cpu_predicted": round(predicted, 2)
        })

    return forecast

# Backward compatibility aliases
def detect_cpu_anomalies(metrics: list) -> list:
    return detect_metric_anomalies(metrics, "cpu_utilization", "", "CPU Utilization")

def forecast_cpu_usage(metrics: list) -> list:
    return forecast_metric_values(metrics, "cpu_utilization")

def predict_future_cost(instance_type: str, state: str, metrics: list) -> float:
    hourly_rate = get_hourly_rate(instance_type)
    base_monthly_cost = hourly_rate * 730
    if state.lower() == "stopped":
        return 0.0
    active_points = [m for m in metrics if getattr(m, "cpu_utilization", 0.0) > 0.5]
    active_ratio = len(active_points) / len(metrics) if metrics else 1.0
    return base_monthly_cost * active_ratio
