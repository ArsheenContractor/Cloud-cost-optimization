"""
Tests for app.policy.policy_engine

Covers the two public entry points:
  - is_action_policy_eligible(resource, action): pure, read-only pre-filter
  - validate_decisions_against_policies(db): writes PolicyEvaluation rows

These are the safety-critical rules that gate whether Automation Engine is
ever allowed to touch a real resource, so each policy branch is tested
explicitly rather than only the "happy path".
"""
from app.policy.policy_engine import (
    is_action_policy_eligible,
    validate_decisions_against_policies,
)
from app.models import PolicyEvaluation
from app.tests.conftest import make_resource, make_decision


# ---------------------------------------------------------------------------
# is_action_policy_eligible: pure function, no DB writes
# ---------------------------------------------------------------------------

class _FakeResource:
    def __init__(self, region="us-east-1", environment="production"):
        self.region = region
        self.tags = {"Environment": environment}


def test_keep_running_always_eligible_regardless_of_environment():
    resource = _FakeResource(region="ap-south-1", environment="production")
    assert is_action_policy_eligible(resource, "Recommend Keep Running") is True


def test_stop_blocked_in_production():
    resource = _FakeResource(environment="production")
    assert is_action_policy_eligible(resource, "Recommend Stop") is False


def test_stop_allowed_in_development():
    resource = _FakeResource(environment="development")
    assert is_action_policy_eligible(resource, "Recommend Stop") is True


def test_delete_bucket_blocked_in_production():
    resource = _FakeResource(environment="production")
    assert is_action_policy_eligible(resource, "Recommend Delete Bucket") is False


def test_action_blocked_outside_allowed_regions():
    resource = _FakeResource(region="ap-south-1", environment="development")
    assert is_action_policy_eligible(resource, "Recommend Resize") is False


def test_resize_allowed_in_production_allowed_region():
    # Resize is not a destructive action, so production protection should not apply.
    resource = _FakeResource(region="us-east-1", environment="production")
    assert is_action_policy_eligible(resource, "Recommend Resize") is True


def test_environment_missing_defaults_to_unknown_and_is_not_blocked():
    resource = _FakeResource(environment="production")
    resource.tags = {}  # no Environment tag at all
    # "unknown" environment should not trigger production protection
    assert is_action_policy_eligible(resource, "Recommend Stop") is True


# ---------------------------------------------------------------------------
# validate_decisions_against_policies: DB-integrated evaluation
# ---------------------------------------------------------------------------

def test_production_stop_is_blocked_and_recorded(db):
    make_resource(db, "i-prod-1", environment="production", region="us-east-1")
    dec = make_decision(db, "i-prod-1", decision="Recommend Stop")

    result = validate_decisions_against_policies(db)

    assert result["status"] == "success"
    ev = db.query(PolicyEvaluation).filter(PolicyEvaluation.decision_id == dec.id).first()
    assert ev is not None
    assert ev.status == "Blocked"
    assert ev.policy_id == 1  # Production Protection Policy
    assert "Production" in ev.reason


def test_development_stop_is_auto_approved(db):
    make_resource(db, "i-dev-1", environment="development", region="us-east-1")
    dec = make_decision(db, "i-dev-1", decision="Recommend Stop")

    validate_decisions_against_policies(db)

    ev = db.query(PolicyEvaluation).filter(PolicyEvaluation.decision_id == dec.id).first()
    assert ev.status == "Approved"
    assert ev.policy_id == 3  # Development Allow Policy


def test_development_delete_is_not_auto_approved(db):
    # Even in Development, destructive delete actions should not be blanket-approved.
    make_resource(db, "i-dev-2", resource_type="s3", environment="development", region="us-east-1")
    dec = make_decision(db, "i-dev-2", decision="Recommend Delete Bucket")

    validate_decisions_against_policies(db)

    ev = db.query(PolicyEvaluation).filter(PolicyEvaluation.decision_id == dec.id).first()
    # Should fall through to manual review, NOT be auto-approved by the Development policy.
    assert ev.status == "Pending Approval"


def test_restricted_region_is_blocked_even_in_development(db):
    make_resource(db, "i-region-1", environment="development", region="ap-south-1")
    dec = make_decision(db, "i-region-1", decision="Recommend Resize")

    validate_decisions_against_policies(db)

    ev = db.query(PolicyEvaluation).filter(PolicyEvaluation.decision_id == dec.id).first()
    assert ev.status == "Blocked"
    assert ev.policy_id == 2  # Allowed Regions Policy


def test_keep_running_is_default_approved_with_no_policy(db):
    make_resource(db, "i-keep-1", environment="production", region="us-east-1")
    dec = make_decision(db, "i-keep-1", decision="Recommend Keep Running")

    validate_decisions_against_policies(db)

    ev = db.query(PolicyEvaluation).filter(PolicyEvaluation.decision_id == dec.id).first()
    assert ev.status == "Approved"
    assert ev.policy_id is None


def test_other_production_actions_go_to_pending_approval(db):
    # e.g. Resize in production is neither blocked nor auto-approved -> manual review
    make_resource(db, "i-prod-2", environment="production", region="us-east-1")
    dec = make_decision(db, "i-prod-2", decision="Recommend Resize")

    validate_decisions_against_policies(db)

    ev = db.query(PolicyEvaluation).filter(PolicyEvaluation.decision_id == dec.id).first()
    assert ev.status == "Pending Approval"


def test_inactive_decisions_are_not_evaluated(db):
    make_resource(db, "i-inactive-1", environment="production", region="us-east-1")
    dec = make_decision(db, "i-inactive-1", decision="Recommend Stop", is_active=False)

    validate_decisions_against_policies(db)

    ev = db.query(PolicyEvaluation).filter(PolicyEvaluation.decision_id == dec.id).first()
    assert ev is None


def test_rerunning_validation_updates_existing_evaluation_not_duplicates(db):
    make_resource(db, "i-rerun-1", environment="production", region="us-east-1")
    dec = make_decision(db, "i-rerun-1", decision="Recommend Stop")

    first = validate_decisions_against_policies(db)
    second = validate_decisions_against_policies(db)

    assert first["evaluations_created"] == 1
    assert second["evaluations_created"] == 0
    assert second["evaluations_updated"] == 1

    count = db.query(PolicyEvaluation).filter(PolicyEvaluation.decision_id == dec.id).count()
    assert count == 1  # not duplicated on rerun


def test_cost_threshold_check_pending_when_savings_below_limit(db, monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "MIN_SAVINGS_THRESHOLD", 10.0)
    make_resource(db, "i-below-1", environment="production", region="us-east-1")
    dec = make_decision(db, "i-below-1", decision="Recommend Resize", estimated_monthly_savings=5.0)

    validate_decisions_against_policies(db)

    ev = db.query(PolicyEvaluation).filter(PolicyEvaluation.decision_id == dec.id).first()
    assert ev is not None
    assert ev.status == "Pending Approval"
    assert ev.policy_id == 4  # Cost Threshold Policy ID
    assert "below threshold" in ev.reason


def test_cost_threshold_check_approved_when_savings_above_limit(db, monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "MIN_SAVINGS_THRESHOLD", 10.0)
    make_resource(db, "i-above-1", environment="production", region="us-east-1")
    dec = make_decision(db, "i-above-1", decision="Recommend Resize", estimated_monthly_savings=15.0)

    validate_decisions_against_policies(db)

    from app.policy.policy_engine import evaluate_all_governance_checks, CloudResource
    res_obj = db.query(CloudResource).filter(CloudResource.resource_id == "i-above-1").first()
    checks = evaluate_all_governance_checks(res_obj, dec)
    cost_check = next(c for c in checks if c["policy_id"] == 4)
    assert cost_check["status"] == "Approved"
    assert "satisfies threshold" in cost_check["reason"]