import pytest
from datetime import datetime, timezone, timedelta
from app.rules.rule_evaluator import evaluate_business_rules
from app.decision.scoring_engine import calculate_factors_and_score
from app.assessment import ResourceAssessment

class DummyResource:
    def __init__(self, resource_id="i-test-prov-1", resource_type="ec2", instance_type="t3.micro", region="ap-southeast-2", tags=None, state="running"):
        self.resource_id = resource_id
        self.resource_type = resource_type
        self.instance_type = instance_type
        self.region = region
        self.tags = tags or {}
        self.state = state
        self.service_metadata = {"instance_type": instance_type}

def test_evidence_coverage_provisional_scoring():
    res = DummyResource(instance_type="t3.micro")
    
    # 1. Test assessment with limited telemetry (e.g. 3 hours of observations)
    prov_assessment = ResourceAssessment(
        utilization_profile="Inactive",
        performance_risk_score=0.0,
        optimization_potential_score=0.95,
        confidence=0.95,
        telemetry_summary={"obs_hours": 3, "avg_cpu": 0.45, "total_network_mb": 0.07},
        telemetry_used_str=""
    )
    
    # 2. Test assessment with mature telemetry (24 hours of observations)
    mature_assessment = ResourceAssessment(
        utilization_profile="Inactive",
        performance_risk_score=0.0,
        optimization_potential_score=0.95,
        confidence=0.95,
        telemetry_summary={"obs_hours": 24, "avg_cpu": 0.45, "total_network_mb": 0.07},
        telemetry_used_str=""
    )
    
    # Run factor calculations
    res_prov = calculate_factors_and_score(res, "Recommend Stop", prov_assessment, baseline_cost=7.59, candidate=None)
    res_mature = calculate_factors_and_score(res, "Recommend Stop", mature_assessment, baseline_cost=7.59, candidate=None)
    
    score_prov = res_prov[8]
    score_mature = res_mature[8]
    
    # Provisional confidence factor should be lower than mature confidence factor
    f_conf_prov = res_prov[3]
    f_conf_mature = res_mature[3]
    
    assert f_conf_prov < f_conf_mature
    assert score_prov < score_mature
    print(f"Provisional Confidence: {f_conf_prov:.4f} | Score: {score_prov:.4f}")
    print(f"Mature Confidence:      {f_conf_mature:.4f} | Score: {score_mature:.4f}")
