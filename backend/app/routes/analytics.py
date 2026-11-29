from fastapi import APIRouter, Depends, Query, HTTPException, status
from sqlalchemy.orm import Session
from typing import List, Dict, Any, Optional
from datetime import datetime, timedelta, timezone

from app.database import get_db
from app.services.pricing import S3_STANDARD_GB_RATE
from app.models import CloudResource, ProcessedMetric
from app.analytics import (
    detect_metric_anomalies,
    predict_idle_probability,
    forecast_metric_values,
    INSTANCE_PRICING,
    generate_resource_analytics_reasoning,
    generate_system_analytics_reasoning
)

router = APIRouter(tags=["AI Analytics Engine"])

@router.get("/analytics", status_code=status.HTTP_200_OK)
def get_system_analytics(db: Session = Depends(get_db)):
    """
    Returns system-wide telemetry summary, aggregate load categories,
    Z-score anomaly events, and system AI reasoning from the last 24 hours.
    """
    try:
        # Get active resources
        resources = db.query(CloudResource).filter(~CloudResource.resource_id.like("synth-%")).all()
        total_res = len(resources)
        running_res = len([r for r in resources if r.state.lower() in ["running", "active"]])
        stopped_res = total_res - running_res

        # Get processed metrics from last 24 hours
        time_window = datetime.now(timezone.utc) - timedelta(hours=24)
        all_metrics = db.query(ProcessedMetric).filter(
            ProcessedMetric.timestamp >= time_window,
            ~ProcessedMetric.instance_id.like("synth-%")
        ).all()

        # Load categories aggregate
        categories = {"Low": 0, "Moderate": 0, "High": 0}
        for m in all_metrics:
            cat = m.cpu_load_category
            if cat in categories:
                categories[cat] += 1

        # Anomaly detection per resource type
        all_anomalies = []
        for res in resources:
            res_metrics = [m for m in all_metrics if m.instance_id == res.resource_id]
            if res.resource_type == "ec2":
                anomalies = detect_metric_anomalies(res_metrics, "cpu_utilization", res.resource_id, "CPU Utilization")
            elif res.resource_type == "s3":
                anomalies = detect_metric_anomalies(res_metrics, "network_total_mb", res.resource_id, "Storage Size")
            elif res.resource_type == "lambda":
                anomalies = detect_metric_anomalies(res_metrics, "cpu_utilization", res.resource_id, "Invocations")
            else:
                anomalies = []
            all_anomalies.extend(anomalies)

        # Sort anomalies by timestamp descending
        all_anomalies.sort(key=lambda x: x["timestamp"], reverse=True)

        system_reasoning = generate_system_analytics_reasoning(
            total_instances=total_res,
            running_instances=running_res,
            load_distribution=categories,
            total_anomalies=len(all_anomalies)
        )

        return {
            "summary": {
                "total_instances": total_res,
                "running_instances": running_res,
                "stopped_instances": stopped_res,
                "total_anomalies_detected": len(all_anomalies)
            },
            "load_distribution": categories,
            "anomalies": all_anomalies,
            "system_reasoning": system_reasoning
        }
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to generate system analytics: {str(e)}"
        )

@router.get("/prediction", status_code=status.HTTP_200_OK)
def get_predictions(
    instance_id: Optional[str] = None,
    include_summary: bool = Query(False, description="Include cost forecast summary metrics"),
    db: Session = Depends(get_db)
):
    """
    Returns cost forecasts, idle probabilities, next 4-hour predictions,
    and backend-generated AI reasoning.
    """
    try:
        # Get resources to evaluate
        if instance_id:
            resources = db.query(CloudResource).filter(CloudResource.resource_id == instance_id, ~CloudResource.resource_id.like("synth-%")).all()
            if not resources:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Resource {instance_id} not found."
                )
        else:
            resources = db.query(CloudResource).filter(~CloudResource.resource_id.like("synth-%")).all()

        predictions = []
        time_window = datetime.now(timezone.utc) - timedelta(hours=24)

        sums = {
            "ec2": {"prob_sum": 0.0, "base_sum": 0.0, "pred_sum": 0.0, "count": 0, "anomalies_count": 0},
            "s3": {"prob_sum": 0.0, "base_sum": 0.0, "pred_sum": 0.0, "count": 0, "anomalies_count": 0},
            "lambda": {"prob_sum": 0.0, "base_sum": 0.0, "pred_sum": 0.0, "count": 0, "anomalies_count": 0}
        }

        # Batch-load all ProcessedMetric records for all resources in a single query
        resource_ids = [res.resource_id for res in resources]
        all_metrics = db.query(ProcessedMetric).filter(
            ProcessedMetric.instance_id.in_(resource_ids),
            ProcessedMetric.timestamp >= time_window
        ).all()

        # Group metrics by instance_id in memory
        metrics_by_resource = {}
        for m in all_metrics:
            metrics_by_resource.setdefault(m.instance_id, []).append(m)

        # Batch-load all candidates and decisions (ordering by id desc to get the latest)
        from app.models import OptimizationCandidate, OptimizationDecision
        candidates = db.query(OptimizationCandidate).order_by(OptimizationCandidate.id.desc()).all()
        candidates_by_res = {}
        for c in candidates:
            if c.instance_id not in candidates_by_res:
                candidates_by_res[c.instance_id] = c

        decisions = db.query(OptimizationDecision).filter(OptimizationDecision.is_primary == True).order_by(OptimizationDecision.id.desc()).all()
        decisions_by_res = {}
        for d in decisions:
            if d.instance_id not in decisions_by_res:
                decisions_by_res[d.instance_id] = d

        from app.assessment import AssessmentEngine
        from app.decision.scoring_engine import calculate_baseline_cost

        for res in resources:
            metrics = metrics_by_resource.get(res.resource_id, [])
            candidate = candidates_by_res.get(res.resource_id)
            decision = decisions_by_res.get(res.resource_id)
            
            # Assess resource using AssessmentEngine to get real ML predictions
            assessment = AssessmentEngine.assess_resource(db, res, candidate)

            # 1. Idle/Inactive/Unused Probability
            idle_prob = predict_idle_probability(metrics)

            # 2. Baseline cost using identical pricing helpers
            base_monthly_cost = calculate_baseline_cost(res, assessment, db)

            # 3. Service-Specific Cost Calculations & Anomalies
            if res.resource_type == "ec2":
                hourly_rate = INSTANCE_PRICING.get(res.instance_type.lower(), 0.05)
                if res.state.lower() == "stopped":
                    predicted_monthly_cost = 0.0
                    active_ratio = 0.0
                else:
                    active_points = [m for m in metrics if m.cpu_utilization > 0.5]
                    active_ratio = len(active_points) / len(metrics) if metrics else 1.0
                    predicted_monthly_cost = base_monthly_cost * active_ratio
                
                # CPU Forecast & Anomalies
                cpu_forecast = forecast_metric_values(metrics, "cpu_utilization")
                anomalies = detect_metric_anomalies(metrics, "cpu_utilization", res.resource_id, "CPU Utilization")
                
            elif res.resource_type == "s3":
                hourly_rate = 0.0
                predicted_monthly_cost = base_monthly_cost
                active_ratio = 1.0
                
                # Storage size forecast & Anomalies
                cpu_forecast = forecast_metric_values(metrics, "network_total_mb")
                anomalies = detect_metric_anomalies(metrics, "network_total_mb", res.resource_id, "Storage Size")
                
            elif res.resource_type == "lambda":
                hourly_rate = 0.0
                predicted_monthly_cost = base_monthly_cost
                total_inv = sum(m.cpu_utilization for m in metrics) if metrics else 0.0
                active_ratio = 1.0 if total_inv > 0 else 0.0
                
                # Invocations forecast & Anomalies
                cpu_forecast = forecast_metric_values(metrics, "cpu_utilization")
                anomalies = detect_metric_anomalies(metrics, "cpu_utilization", res.resource_id, "Invocations")
            else:
                continue

            reasoning = generate_resource_analytics_reasoning(
                metrics=metrics,
                resource_type=res.resource_type,
                state=res.state,
                idle_prob=idle_prob,
                cpu_forecast=cpu_forecast,
                anomalies=anomalies,
                base_monthly_cost=base_monthly_cost,
                predicted_monthly_cost=predicted_monthly_cost,
                active_ratio=active_ratio
            )

            # Resolve the rule name dynamically from candidate finding or latest 24h telemetry metrics to ensure correctness
            rule_name = "No Active Alert"
            if candidate and candidate.is_active:
                rule_name = candidate.rule_name
            elif decision and "Keep" not in decision.decision:
                if res.resource_type == "ec2":
                    avg_cpu = sum(m.cpu_utilization for m in metrics) / len(metrics) if metrics else 0.0
                    total_network_mb = sum(m.network_total_mb for m in metrics) if metrics else 0.0
                    if avg_cpu < 5.0 and total_network_mb < 5.0:
                        rule_name = "Idle Resource"
                    elif avg_cpu < 15.0 and total_network_mb < 50.0:
                        rule_name = "Underutilized Resource"
                    else:
                        rule_name = "Oversized Resource"
                elif res.resource_type == "s3":
                    latest_size_mb = metrics[-1].network_total_mb if metrics else 0.0
                    if latest_size_mb < 0.1:
                        rule_name = "Empty Bucket"
                    elif latest_size_mb < 50.0:
                        rule_name = "Inactive Bucket"
                    else:
                        rule_name = "Storage Class Optimization"
                elif res.resource_type == "lambda":
                    total_inv = sum(m.cpu_utilization for m in metrics) if metrics else 0.0
                    if total_inv == 0:
                        rule_name = "Unused Function"
                    else:
                        rule_name = "Memory Optimization"

            # Calculate the actual evaluation timestamp from rule engine candidate, decision, or latest telemetry point
            last_evaluated = None
            if candidate and candidate.created_at:
                last_evaluated = candidate.created_at.isoformat()
            elif decision and decision.created_at:
                last_evaluated = decision.created_at.isoformat()
            elif metrics:
                last_evaluated = metrics[-1].timestamp.isoformat()
            else:
                last_evaluated = datetime.now(timezone.utc).isoformat()

            pred_dict = {
                "instance_id": res.resource_id,
                "instance_type": getattr(res, "instance_type", "unknown") if res.resource_type == "ec2" else res.resource_type.upper(),
                "state": res.state,
                "idle_probability": idle_prob,
                "hourly_rate": hourly_rate,
                "base_monthly_cost": round(base_monthly_cost, 2),
                "predicted_monthly_cost": round(predicted_monthly_cost, 2),
                "active_ratio": round(active_ratio, 4),
                "service_metadata": res.service_metadata or {},
                "reasoning": reasoning,
                "utilization_profile": assessment.utilization_profile,
                "optimization_potential_score": assessment.optimization_potential_score,
                "performance_risk_score": assessment.performance_risk_score,
                "confidence": assessment.confidence,
                "rule_name": rule_name,
                "recommendation": decision.decision if decision else "Recommend Keep Running",
                "last_evaluated": last_evaluated
            }

            forecast_points = [
                {
                    "timestamp": f["timestamp"],
                    "cpu_predicted": f["cpu_predicted"]
                }
                for f in cpu_forecast
            ]

            if res.resource_type == "ec2":
                pred_dict["cpu_forecast"] = forecast_points
            elif res.resource_type == "s3":
                pred_dict["size_forecast"] = forecast_points
            elif res.resource_type == "lambda":
                pred_dict["invocations_forecast"] = forecast_points

            predictions.append(pred_dict)

            t = res.resource_type
            if t in sums:
                sums[t]["prob_sum"] += idle_prob
                sums[t]["base_sum"] += base_monthly_cost
                sums[t]["pred_sum"] += predicted_monthly_cost
                sums[t]["count"] += 1
                sums[t]["anomalies_count"] += len(anomalies)

        # Return single object if filtered by instance_id, else return list/wrapper
        if instance_id and predictions:
            return predictions[0]
            
        if not include_summary:
            return predictions

        summary = {}
        for t, s in sums.items():
            cnt = s["count"]
            summary[t] = {
                "avgProb": round(s["prob_sum"] / cnt) if cnt > 0 else 0,
                "anomaliesCount": s["anomalies_count"],
                "baseCost": round(s["base_sum"], 2),
                "predCost": round(s["pred_sum"], 2)
            }

        return {
            "predictions": predictions,
            "summary": summary
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to generate predictions: {str(e)}"
        )
