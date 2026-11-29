import sqlalchemy as sa
from sqlalchemy.orm import Session
from typing import Optional, List, Dict, Any, Tuple

from app.models import CloudResource, OptimizationCandidate, OptimizationDecision
from app.config import settings
from app.services.pricing import (
    get_ec2_monthly_cost,
    get_s3_monthly_cost,
    get_s3_glacier_monthly_cost,
    get_s3_ia_monthly_cost,
    get_lambda_monthly_cost
)

STRATEGY_VERSION = "v1.0.0"

def calculate_baseline_cost(resource: CloudResource, assessment: Optional[Any], db: Optional[Session] = None) -> float:
    """
    Calculates the baseline monthly cost of the resource before optimization.
    """
    try:
        if resource.resource_type == "ec2":
            return get_ec2_monthly_cost(resource.instance_type)
            
        elif resource.resource_type == "s3":
            total_size_mb = 0.0
            if assessment and assessment.telemetry_summary and "total_size_mb" in assessment.telemetry_summary:
                total_size_mb = assessment.telemetry_summary["total_size_mb"]
            elif db:
                from app.models import ProcessedMetric
                latest_pm = db.query(ProcessedMetric).filter(
                    ProcessedMetric.instance_id == resource.resource_id
                ).order_by(ProcessedMetric.timestamp.desc()).first()
                if latest_pm:
                    total_size_mb = latest_pm.network_total_mb
            
            if total_size_mb == 0.0 and resource.service_metadata:
                size_bytes = resource.service_metadata.get("size_bytes", 0.0)
                total_size_mb = size_bytes / (1024.0 ** 2)

            total_size_bytes = total_size_mb * (1024.0 ** 2)
            return get_s3_monthly_cost(total_size_bytes)
            
        elif resource.resource_type == "lambda":
            memory_size = resource.service_metadata.get("memory_size", 128) if resource.service_metadata else 128
            total_inv = None
            avg_dur = None
            if assessment and assessment.telemetry_summary:
                total_inv = assessment.telemetry_summary.get("total_invocations") or assessment.telemetry_summary.get("invocations_sum")
                avg_dur = assessment.telemetry_summary.get("avg_duration_ms") or assessment.telemetry_summary.get("duration_ms_mean")
            
            if (total_inv is None or avg_dur is None) and db:
                from app.models import ProcessedMetric
                from datetime import datetime, timedelta, timezone
                time_window = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(hours=24)
                pms = db.query(ProcessedMetric).filter(
                    ProcessedMetric.instance_id == resource.resource_id,
                    ProcessedMetric.timestamp >= time_window
                ).all()
                if pms:
                    total_inv = sum(pm.cpu_utilization for pm in pms if pm.cpu_utilization is not None)
                    dur_pts = [pm.network_total_mb for pm in pms if pm.network_total_mb is not None and pm.network_total_mb > 0]
                    avg_dur = sum(dur_pts) / len(dur_pts) if dur_pts else (resource.service_metadata or {}).get("avg_duration_ms", 100.0)
            
            if total_inv is None:
                total_inv = (resource.service_metadata or {}).get("invocations_24h", 0.0)
            if avg_dur is None:
                avg_dur = (resource.service_metadata or {}).get("avg_duration_ms", 100.0)

            total_inv = float(total_inv)
            avg_dur = float(avg_dur) if avg_dur and avg_dur > 0 else 100.0
            monthly_invocations = total_inv * 30.0
            computed_cost = get_lambda_monthly_cost(memory_size, monthly_invocations, avg_dur)
            if 0.0 < computed_cost < 0.01:
                return 0.01
            return round(computed_cost, 2)
    except Exception:
        pass
    return 0.0

def calculate_estimated_savings(
    resource: CloudResource,
    action: str,
    assessment: Optional[Any],
    baseline_cost: float
) -> float:
    """
    Calculates estimated monthly savings for a candidate action based on its baseline cost.
    """
    if action in ["Recommend Keep Running", "Recommend Keep Standard", "Recommend Keep Current"]:
        return 0.0

    if resource.resource_type == "ec2":
        if (resource.state or "").lower() != "running":
            return 0.0
        if action == "Recommend Stop":
            return baseline_cost
        elif action == "Recommend Resize":
            if not assessment:
                return 0.0
            if assessment.telemetry_summary.get("memory_is_missing", False):
                # Critical memory telemetry is missing -> $0 savings / safety review behavior
                return 0.0
            opt_pot = assessment.optimization_potential_score
            return baseline_cost * opt_pot
        elif action == "Recommend Schedule Stop Start":
            profile = assessment.utilization_profile if assessment else "Steady"
            # Require objective evidence of off-peak idle / cyclical patterns
            if profile not in ["Cyclic", "Bursty", "Off_Peak_Idle", "Inactive"] and not (assessment and assessment.optimization_potential_score >= 0.80):
                return 0.0
            return baseline_cost * 0.3

    elif resource.resource_type == "s3":
        if action == "Recommend Delete Bucket":
            return round(max(1.00, baseline_cost), 2)
        elif action == "Recommend Glacier Transition":
            total_size_mb = assessment.telemetry_summary.get("total_size_mb", 0.0) if assessment else 0.0
            total_size_bytes = total_size_mb * (1024.0 ** 2)
            glacier_cost = get_s3_glacier_monthly_cost(total_size_bytes)
            savings = max(0.0, baseline_cost - glacier_cost)
            return round(max(0.50, savings), 2)
        elif action == "Recommend Infrequent Access Transition":
            total_size_mb = assessment.telemetry_summary.get("total_size_mb", 0.0) if assessment else 0.0
            total_size_bytes = total_size_mb * (1024.0 ** 2)
            ia_cost = get_s3_ia_monthly_cost(total_size_bytes)
            savings = max(0.0, baseline_cost - ia_cost)
            return round(max(0.50, savings), 2)
        elif action == "Recommend Multi Tier Lifecycle":
            return round(max(0.50, baseline_cost * 0.25), 2)

    elif resource.resource_type == "lambda":
        if action == "Recommend Delete Function":
            return round(max(1.00, baseline_cost), 2)
        elif action == "Recommend Memory Downscale":
            curr_mem = resource.service_metadata.get("memory_size", 128) if resource.service_metadata else 128
            if curr_mem <= 128:
                return 0.0
            total_inv = (assessment.telemetry_summary.get("total_invocations") if assessment else None) or (assessment.telemetry_summary.get("invocations_sum", 0.0) if assessment else 0.0)
            total_inv = total_inv if total_inv is not None else 0.0
            avg_dur = (assessment.telemetry_summary.get("avg_duration_ms") if assessment else None) or (assessment.telemetry_summary.get("duration_ms_mean", 100.0) if assessment else 100.0)
            avg_dur = avg_dur if avg_dur is not None else 100.0
            monthly_invocations = total_inv * 30.0
            downscaled_cost = get_lambda_monthly_cost(128, monthly_invocations, avg_dur)
            savings = max(0.0, baseline_cost - downscaled_cost)
            if 0.0 < savings < 0.01:
                return 0.01
            return round(savings, 2)
        elif action == "Recommend Memory Upscale":
            # Negative savings (cost increases slightly for better performance)
            return -0.1 * baseline_cost
        elif action == "Recommend Concurrency Limit Adjust":
            return 0.0

    return 0.0

def calculate_factors_and_score(
    resource: CloudResource,
    action: str,
    assessment: Optional[Any],
    baseline_cost: float,
    candidate: Optional[OptimizationCandidate]
) -> Tuple[float, float, float, float, float, float, float, float, float]:
    """
    Computes all four normalized scoring factors and weights, yielding the final decision score.
    """
    # 1. Cost Savings Factor
    est_savings = calculate_estimated_savings(resource, action, assessment, baseline_cost)
    if baseline_cost > 0.0:
        F_cost = max(0.0, min(1.0, est_savings / baseline_cost))
    else:
        F_cost = 0.0

    # 2. Performance Safety Factor
    # NOTE: The effective raw risk threshold is not a fixed 0.5. It depends on the utilization profile (M_profile).
    # Bursty/Cyclic workloads are penalized more strictly with a 1.2 multiplier, meaning they reach the High Risk
    # threshold (F_performance < 0.5) at a raw performance_risk_score of >0.41, compared to >0.50 for Steady/Inactive.
    rule_name = candidate.rule_name if candidate else None
    if action in ["Recommend Stop", "Recommend Delete Bucket", "Recommend Delete Function"] and rule_name not in ["Idle Resource", "Empty Bucket", "Unused Function"]:
        F_performance = 0.0
    else:
        risk = assessment.performance_risk_score if assessment else 0.0
        profile = assessment.utilization_profile if assessment else "Steady"
        profile_modifiers = {
            "Bursty": 1.2,
            "Cyclic": 1.2,
            "Steady": 1.0,
            "Low_Utility": 1.0,
            "Inactive": 1.0
        }
        M_profile = profile_modifiers.get(profile, 1.0)
        F_performance = max(0.0, min(1.0, 1.0 - (risk * M_profile)))

    # 3. Operational Feasibility Factor
    feasibility_map = {
        "Recommend Keep Running": settings.FEASIBILITY_KEEP_RUNNING,
        "Recommend Keep Standard": settings.FEASIBILITY_KEEP_RUNNING,
        "Recommend Keep Current": settings.FEASIBILITY_KEEP_RUNNING,
        "Recommend Memory Downscale": settings.FEASIBILITY_MEMORY_DOWNSCALE,
        "Recommend Memory Upscale": settings.FEASIBILITY_MEMORY_DOWNSCALE,
        "Recommend Infrequent Access Transition": settings.FEASIBILITY_S3_IA_TRANSITION,
        "Recommend Glacier Transition": settings.FEASIBILITY_S3_GLACIER_TRANSITION,
        "Recommend Multi Tier Lifecycle": settings.FEASIBILITY_LIFECYCLE_POLICY,
        "Recommend Concurrency Limit Adjust": settings.FEASIBILITY_LAMBDA_CONCURRENCY,
        "Recommend Resize": settings.FEASIBILITY_EC2_RESIZE,
        "Recommend Schedule Stop Start": settings.FEASIBILITY_LIFECYCLE_POLICY,
        "Recommend Stop": settings.FEASIBILITY_EC2_STOP,
        "Recommend Delete Function": settings.FEASIBILITY_DELETE_FUNCTION,
        "Recommend Delete Bucket": settings.FEASIBILITY_DELETE_BUCKET
    }
    F_feasibility = feasibility_map.get(action, 0.5)

    # 4. Decision Confidence Factor
    C_ML = assessment.confidence if assessment else 1.0
    
    # Calculate telemetry coverage dynamically based on genuine observation window
    telemetry_summary = assessment.telemetry_summary if assessment else {}
    obs_hours = telemetry_summary.get("obs_hours")
    if obs_hours is not None and float(obs_hours) > 0:
        C_telemetry = max(0.25, min(1.0, float(obs_hours) / 24.0))
    else:
        C_telemetry = 1.0
    
    # Simple agreement check
    C_agreement = 0.8
    if candidate:
        rule = candidate.rule_name
        if rule == "Idle Resource" and action in ["Recommend Stop", "Recommend Delete Bucket", "Recommend Delete Function"]:
            C_agreement = 1.0
        elif rule in ["Underutilized Resource", "Oversized Resource", "Memory Optimization", "Storage Class Optimization"] and action in ["Recommend Resize", "Recommend Glacier Transition", "Recommend Infrequent Access Transition", "Recommend Multi Tier Lifecycle", "Recommend Memory Downscale"]:
            C_agreement = 1.0
        elif action in ["Recommend Keep Running", "Recommend Keep Standard", "Recommend Keep Current"]:
            C_agreement = 0.8
        else:
            C_agreement = 0.5

    opt_potential = assessment.optimization_potential_score if assessment else 0.0
    F_confidence = 0.4 * C_ML + 0.3 * C_telemetry + 0.2 * C_agreement + 0.1 * opt_potential
    F_confidence = max(0.0, min(1.0, F_confidence))

    # Resolve Weights based on environment tag
    tags = resource.tags or {}
    env = tags.get("Environment", "unknown").lower()
    if "prod" in env:
        w_cost = 0.20
        w_perf = 0.50
        w_feas = 0.20
        w_conf = 0.10
    elif "dev" in env or "test" in env:
        w_cost = 0.50
        w_perf = 0.20
        w_feas = 0.20
        w_conf = 0.10
    else:
        w_cost = 0.35
        w_perf = 0.35
        w_feas = 0.20
        w_conf = 0.10

    # Score calculation
    score = w_cost * F_cost + w_perf * F_performance + w_feas * F_feasibility + w_conf * F_confidence
    return F_cost, F_performance, F_feasibility, F_confidence, w_cost, w_perf, w_feas, w_conf, score

def generate_and_score_all_actions(db: Session, resource: CloudResource) -> List[OptimizationDecision]:
    """
    Evaluates, scores, ranks, and filters all candidate actions for a resource.
    """
    candidate = db.query(OptimizationCandidate).filter(
        OptimizationCandidate.instance_id == resource.resource_id,
        OptimizationCandidate.is_active == True
    ).first()

    from app.assessment import AssessmentEngine
    assessment = AssessmentEngine.assess_resource(db, resource, candidate)

    # Determine action set
    if resource.resource_type == "ec2":
        is_running = (resource.state or "").lower() == "running"
        if not is_running:
            # FinOps Safety Rule: Instances that are stopped/offline consume zero compute.
            # Stop, resize, or scheduling recommendations must ONLY be generated when the instance is actively running.
            return []
        actions = [
            "Recommend Keep Running",
            "Recommend Stop",
            "Recommend Resize",
            "Recommend Schedule Stop Start"
        ]
    elif resource.resource_type == "s3":
        actions = [
            "Recommend Keep Standard",
            "Recommend Delete Bucket",
            "Recommend Glacier Transition",
            "Recommend Infrequent Access Transition",
            "Recommend Multi Tier Lifecycle"
        ]
    elif resource.resource_type == "lambda":
        actions = [
            "Recommend Keep Current",
            "Recommend Delete Function",
            "Recommend Memory Downscale",
            "Recommend Memory Upscale",
            "Recommend Concurrency Limit Adjust"
        ]
    else:
        return []

    baseline_cost = calculate_baseline_cost(resource, assessment, db)

    decisions_list = []
    from app.policy.policy_engine import get_action_policy_eligibility

    for action in actions:
        is_compliant, policy_reason = get_action_policy_eligibility(resource, action)
        
        # Operational Safety: Block destructive actions for active resources
        # A destructive action (Stop, Delete Bucket, Delete Function) is only allowed if qualified as inactive/idle
        rule_name = candidate.rule_name if candidate else None
        if action == "Recommend Delete Function" and rule_name != "Unused Function":
            is_compliant = False
            policy_reason = "Blocked: Destructive delete function action is not allowed on active workloads."
        elif action == "Recommend Delete Bucket" and rule_name not in ["Empty Bucket", "Inactive Bucket"]:
            is_compliant = False
            policy_reason = "Blocked: Destructive delete bucket action is not allowed on active storage."
        elif action == "Recommend Stop" and rule_name not in ["Idle Resource"]:
            is_compliant = False
            policy_reason = "Blocked: Stop instance action is not allowed on active workloads."
        elif action == "Recommend Memory Downscale":
            curr_mem = resource.service_metadata.get("memory_size", 128) if resource.service_metadata else 128
            if curr_mem <= 128:
                is_compliant = False
                policy_reason = "Blocked: Lambda function is already configured at the AWS minimum memory limit (128 MB)."

        est_savings = calculate_estimated_savings(resource, action, assessment, baseline_cost)
        is_automatable = action in ["Recommend Stop", "Recommend Delete Bucket", "Recommend Delete Function"]

        if not is_compliant:
            # Excluded from ranking: score is None
            dec = {
                "decision": action,
                "is_policy_compliant": False,
                "is_automatable": is_automatable,
                "decision_score": None,
                "scoring_details": {
                    "is_policy_compliant": False,
                    "reason": policy_reason
                },
                "estimated_savings": round(est_savings, 2),
                "confidence_score": 1.0,
                "risk_level": "High"
            }
            decisions_list.append(dec)
        else:
            F_cost, F_performance, F_feasibility, F_confidence, w_cost, w_perf, w_feas, w_conf, score = calculate_factors_and_score(
                resource, action, assessment, baseline_cost, candidate
            )

            if F_performance >= 0.8:
                risk_level = "Low"
            elif F_performance >= 0.5:
                risk_level = "Medium"
            else:
                risk_level = "High"

            dec = {
                "decision": action,
                "is_policy_compliant": True,
                "is_automatable": is_automatable,
                "decision_score": round(score, 4),
                "scoring_details": {
                    "factors": {
                        "cost_savings": round(F_cost, 4),
                        "performance_safety": round(F_performance, 4),
                        "operational_feasibility": round(F_feasibility, 4),
                        "decision_confidence": round(F_confidence, 4)
                    },
                    "weights": {
                        "cost_savings": w_cost,
                        "performance_safety": w_perf,
                        "operational_feasibility": w_feas,
                        "decision_confidence": w_conf
                    }
                },
                "estimated_savings": round(est_savings, 2),
                "confidence_score": round(F_confidence, 4),
                "risk_level": risk_level
            }
            decisions_list.append(dec)

    # Separate compliant and non-compliant
    compliant = [d for d in decisions_list if d["is_policy_compliant"]]
    non_compliant = [d for d in decisions_list if not d["is_policy_compliant"]]

    # Sort compliant with deterministic tie-breaking:
    # 1. Decision Score (DESC)
    # 2. Savings (DESC)
    # 3. Performance Safety (DESC)
    # 4. Alphabetical Action Name (ASC)
    compliant.sort(key=lambda d: (
        -d["decision_score"],
        -d["estimated_savings"],
        -d["scoring_details"]["factors"]["performance_safety"],
        d["decision"]
    ))

    # Assign rank order and primary flag
    ranked_decisions = []
    
    # 1. Process compliant actions
    for i, d in enumerate(compliant):
        rank = i + 1
        d["rank_order"] = rank
        d["is_primary"] = (rank == 1)
        ranked_decisions.append(d)

    # 2. Process non-compliant actions
    for i, d in enumerate(non_compliant):
        d["rank_order"] = len(compliant) + i + 1
        d["is_primary"] = False
        ranked_decisions.append(d)

    # Save to OptimizationDecision table
    created_decisions = []
    
    # Check if primary recommendation confidence is below operator threshold
    primary_low_confidence = False
    if compliant:
        primary_confidence = compliant[0]["confidence_score"]
        if primary_confidence < settings.CONFIDENCE_THRESHOLD:
            primary_low_confidence = True

    for d in ranked_decisions:
        # Check EC2 memory missingness safeguard
        if resource.resource_type == "ec2" and d["decision"] == "Recommend Resize":
            memory_is_missing = False
            if assessment and assessment.telemetry_summary:
                memory_is_missing = assessment.telemetry_summary.get("memory_is_missing", False)
            if memory_is_missing:
                d["confidence_score"] = 0.0
                d["risk_level"] = "High"
                d["estimated_savings"] = 0.0
                d["decision_score"] = 0.0
                if "scoring_details" in d and "factors" in d["scoring_details"]:
                    d["scoring_details"]["factors"]["cost_savings"] = 0.0
                    d["scoring_details"]["factors"]["decision_confidence"] = 0.0
                rationale_text = f"Action '{d['decision']}' is flagged for manual review due to missing memory telemetry."
                new_dec = OptimizationDecision(
                    instance_id=resource.resource_id,
                    candidate_id=candidate.id if candidate else None,
                    decision=d["decision"],
                    rank_priority=d["rank_order"],
                    rank_order=d["rank_order"],
                    is_primary=d["is_primary"],
                    is_policy_compliant=d["is_policy_compliant"],
                    decision_score=d["decision_score"],
                    decision_strategy_version=STRATEGY_VERSION,
                    scoring_details=d["scoring_details"],
                    estimated_monthly_savings=d["estimated_savings"],
                    rationale=rationale_text,
                    confidence_score=d["confidence_score"],
                    risk_level=d["risk_level"],
                    is_active=d["is_primary"]
                )
                db.add(new_dec)
                created_decisions.append(new_dec)
                continue

        # Check S3 requests missingness safeguard
        if resource.resource_type == "s3" and d["decision"] == "Recommend Glacier Transition":
            api_requests_is_missing = False
            if assessment and assessment.telemetry_summary:
                api_requests_is_missing = assessment.telemetry_summary.get("api_requests_is_missing", False)
            if api_requests_is_missing:
                d["confidence_score"] = 0.0
                d["risk_level"] = "High"
                d["estimated_savings"] = 0.0
                d["decision_score"] = 0.0
                if "scoring_details" in d and "factors" in d["scoring_details"]:
                    d["scoring_details"]["factors"]["cost_savings"] = 0.0
                    d["scoring_details"]["factors"]["decision_confidence"] = 0.0
                rationale_text = f"Action '{d['decision']}' is flagged for manual review due to missing API requests telemetry."
                new_dec = OptimizationDecision(
                    instance_id=resource.resource_id,
                    candidate_id=candidate.id if candidate else None,
                    decision=d["decision"],
                    rank_priority=d["rank_order"],
                    rank_order=d["rank_order"],
                    is_primary=d["is_primary"],
                    is_policy_compliant=d["is_policy_compliant"],
                    decision_score=d["decision_score"],
                    decision_strategy_version=STRATEGY_VERSION,
                    scoring_details=d["scoring_details"],
                    estimated_monthly_savings=d["estimated_savings"],
                    rationale=rationale_text,
                    confidence_score=d["confidence_score"],
                    risk_level=d["risk_level"],
                    is_active=d["is_primary"]
                )
                db.add(new_dec)
                created_decisions.append(new_dec)
                continue

        # Construct rationale explaining scoring components
        if d["is_policy_compliant"]:
            factors = d["scoring_details"]["factors"]
            weights = d["scoring_details"]["weights"]
            rationale_text = (
                f"Action '{d['decision']}' scored {d['decision_score']} "
                f"(Cost Savings: {factors['cost_savings']} * {weights['cost_savings']}, "
                f"Safety: {factors['performance_safety']} * {weights['performance_safety']}, "
                f"Feasibility: {factors['operational_feasibility']} * {weights['operational_feasibility']}, "
                f"Confidence: {factors['decision_confidence']} * {weights['decision_confidence']})."
            )
            if primary_low_confidence and d["is_primary"]:
                rationale_text += f" Flagged for manual review due to confidence ({d['confidence_score']}) below threshold ({settings.CONFIDENCE_THRESHOLD})."
        else:
            rationale_text = f"Action '{d['decision']}' is excluded from ranking. {d['scoring_details']['reason']}"

        new_dec = OptimizationDecision(
            instance_id=resource.resource_id,
            candidate_id=candidate.id if candidate else None,
            decision=d["decision"],
            rank_priority=d["rank_order"],  # Keep backward compatible mapping to rank_priority
            rank_order=d["rank_order"],
            is_primary=d["is_primary"],
            is_policy_compliant=d["is_policy_compliant"],
            decision_score=d["decision_score"],
            decision_strategy_version=STRATEGY_VERSION,
            scoring_details=d["scoring_details"],
            estimated_monthly_savings=d["estimated_savings"],
            rationale=rationale_text,
            confidence_score=d["confidence_score"],
            risk_level=d["risk_level"],
            is_active=d["is_primary"]  # Only primary is active initially
        )
        db.add(new_dec)
        created_decisions.append(new_dec)

    return created_decisions
