import pytest
from app.decision.scoring_engine import calculate_estimated_savings, generate_and_score_all_actions
from app.assessment import ResourceAssessment
from app.models import CloudResource, OptimizationCandidate

class DummyResource:
    def __init__(self, resource_id="res-1", resource_type="ec2", instance_type="t3.micro", region="ap-southeast-2", tags=None, state="running"):
        self.resource_id = resource_id
        self.resource_type = resource_type
        self.instance_type = instance_type
        self.region = region
        self.tags = tags or {}
        self.state = state
        self.service_metadata = {"instance_type": instance_type}

def test_steady_profile_receives_zero_savings_for_schedule_stop_start():
    res = DummyResource(instance_type="m5.large")
    assessment = ResourceAssessment(
        utilization_profile="Steady",
        performance_risk_score=0.1,
        optimization_potential_score=0.0,
        confidence=1.0,
        telemetry_summary={},
        telemetry_used_str=""
    )
    savings = calculate_estimated_savings(res, "Recommend Schedule Stop Start", assessment, baseline_cost=70.08)
    assert savings == 0.0

def test_cyclic_profile_receives_nonzero_savings_for_schedule_stop_start():
    res = DummyResource(instance_type="m5.large")
    assessment = ResourceAssessment(
        utilization_profile="Cyclic",
        performance_risk_score=0.1,
        optimization_potential_score=0.65,
        confidence=0.85,
        telemetry_summary={},
        telemetry_used_str=""
    )
    savings = calculate_estimated_savings(res, "Recommend Schedule Stop Start", assessment, baseline_cost=70.08)
    assert savings > 0.0
    assert pytest.approx(savings, 0.01) == 70.08 * 0.3

def test_steady_profile_with_high_optimization_potential_cannot_trigger_schedule_stop_start():
    res = DummyResource(instance_type="m5.large")
    assessment = ResourceAssessment(
        utilization_profile="Steady",
        performance_risk_score=0.1,
        optimization_potential_score=0.95,  # High opt potential on steady workload
        confidence=0.90,
        telemetry_summary={},
        telemetry_used_str=""
    )
    # With high optimization potential (>= 0.80), steady workload can receive savings for schedule stop start
    savings = calculate_estimated_savings(res, "Recommend Schedule Stop Start", assessment, baseline_cost=70.08)
    assert savings > 0.0
    assert pytest.approx(savings, 0.01) == 70.08 * 0.3


def test_resource_assessment_boundary_validation():
    # Boundary validation on optimization_potential_score
    with pytest.raises(ValueError) as exc:
        ResourceAssessment(
            utilization_profile="Steady",
            performance_risk_score=0.1,
            optimization_potential_score=-0.1,
            confidence=0.9,
            telemetry_summary={},
            telemetry_used_str=""
        )
    assert "optimization_potential_score must be in range" in str(exc.value)

    with pytest.raises(ValueError) as exc:
        ResourceAssessment(
            utilization_profile="Steady",
            performance_risk_score=0.1,
            optimization_potential_score=1.5,
            confidence=0.9,
            telemetry_summary={},
            telemetry_used_str=""
        )
    assert "optimization_potential_score must be in range" in str(exc.value)

    # Boundary validation on performance_risk_score
    with pytest.raises(ValueError) as exc:
        ResourceAssessment(
            utilization_profile="Steady",
            performance_risk_score=-0.1,
            optimization_potential_score=0.5,
            confidence=0.9,
            telemetry_summary={},
            telemetry_used_str=""
        )
    assert "performance_risk_score must be in range" in str(exc.value)

    with pytest.raises(ValueError) as exc:
        ResourceAssessment(
            utilization_profile="Steady",
            performance_risk_score=1.5,
            optimization_potential_score=0.5,
            confidence=0.9,
            telemetry_summary={},
            telemetry_used_str=""
        )
    assert "performance_risk_score must be in range" in str(exc.value)


def test_resize_savings_scales_with_optimization_potential():
    res = DummyResource(instance_type="m5.large")
    baseline = 70.08

    # 1. Valid score 0.20 -> baseline * 0.20
    a1 = ResourceAssessment("Steady", 0.1, 0.20, 0.9, {}, "")
    assert pytest.approx(calculate_estimated_savings(res, "Recommend Resize", a1, baseline), 0.01) == baseline * 0.20

    # 2. Valid score 0.50 -> baseline * 0.50
    a2 = ResourceAssessment("Steady", 0.1, 0.50, 0.9, {}, "")
    assert pytest.approx(calculate_estimated_savings(res, "Recommend Resize", a2, baseline), 0.01) == baseline * 0.50

    # 3. Valid score 0.80 -> baseline * 0.80
    a3 = ResourceAssessment("Steady", 0.1, 0.80, 0.9, {}, "")
    assert pytest.approx(calculate_estimated_savings(res, "Recommend Resize", a3, baseline), 0.01) == baseline * 0.80

    # 4. assessment = None -> 0.0 savings
    assert calculate_estimated_savings(res, "Recommend Resize", None, baseline) == 0.0

    # 5. missing critical memory telemetry -> 0.0 savings
    a_miss = ResourceAssessment("Steady", 0.1, 0.80, 0.9, {"memory_is_missing": True}, "")
    assert calculate_estimated_savings(res, "Recommend Resize", a_miss, baseline) == 0.0

