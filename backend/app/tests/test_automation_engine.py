"""
Tests for app.automation.automation_engine

Validates EC2, S3, and Lambda automation executors:
  - Graceful handling of missing resources (returns FAILED status and records audit/system log)
  - Successful execution in mock mode for EC2, S3, and Lambda resources
"""
import pytest
from app.automation.automation_engine import (
    EC2AutomationExecutor,
    S3AutomationExecutor,
    LambdaAutomationExecutor,
)
from app.models import AutomationAuditLog
from app.tests.conftest import make_resource


# ---------------------------------------------------------------------------
# Missing Resource Graceful Handling Tests
# ---------------------------------------------------------------------------

def test_ec2_executor_missing_resource_returns_failed(db):
    executor = EC2AutomationExecutor(db)
    res = executor.execute_action("i-nonexistent-ec2", "STOP", "system", "MANUAL")
    
    assert res["status"] == "FAILED"
    assert "Resource i-nonexistent-ec2 not found in database." in res["reason"]
    
    # Audit log check
    log = db.query(AutomationAuditLog).filter(AutomationAuditLog.instance_id == "i-nonexistent-ec2").first()
    assert log is not None
    assert log.status == "FAILED"
    assert "Resource i-nonexistent-ec2 not found in database." in log.details


def test_s3_executor_missing_resource_returns_failed(db):
    executor = S3AutomationExecutor(db)
    res = executor.execute_action("s3-nonexistent-bucket", "DELETE", "system", "MANUAL")
    
    assert res["status"] == "FAILED"
    assert "Resource s3-nonexistent-bucket not found in database." in res["reason"]
    
    # Audit log check
    log = db.query(AutomationAuditLog).filter(AutomationAuditLog.instance_id == "s3-nonexistent-bucket").first()
    assert log is not None
    assert log.status == "FAILED"
    assert "Resource s3-nonexistent-bucket not found in database." in log.details


def test_lambda_executor_missing_resource_returns_failed(db):
    executor = LambdaAutomationExecutor(db)
    res = executor.execute_action("lambda-nonexistent-func", "DELETE", "system", "MANUAL")
    
    assert res["status"] == "FAILED"
    assert "Resource lambda-nonexistent-func not found in database." in res["reason"]
    
    # Audit log check
    log = db.query(AutomationAuditLog).filter(AutomationAuditLog.instance_id == "lambda-nonexistent-func").first()
    assert log is not None
    assert log.status == "FAILED"
    assert "Resource lambda-nonexistent-func not found in database." in log.details


# ---------------------------------------------------------------------------
# Existing Mock Mode Execution Tests
# ---------------------------------------------------------------------------

def test_ec2_executor_mock_success(db):
    make_resource(db, "i-test-ec2-1", resource_type="ec2", state="running")
    executor = EC2AutomationExecutor(db)
    res = executor.execute_action("i-test-ec2-1", "STOP", "operator-1", "MANUAL")
    
    assert res["status"] == "SUCCESS"
    log = db.query(AutomationAuditLog).filter(AutomationAuditLog.instance_id == "i-test-ec2-1").first()
    assert log is not None
    assert log.status == "SUCCESS"


def test_s3_executor_mock_success(db):
    make_resource(db, "s3-test-bucket-1", resource_type="s3", state="active")
    executor = S3AutomationExecutor(db)
    res = executor.execute_action("s3-test-bucket-1", "DELETE", "operator-1", "MANUAL")
    
    assert res["status"] == "SUCCESS"
    log = db.query(AutomationAuditLog).filter(AutomationAuditLog.instance_id == "s3-test-bucket-1").first()
    assert log is not None
    assert log.status == "SUCCESS"


def test_lambda_executor_mock_success(db):
    make_resource(db, "lambda-test-func-1", resource_type="lambda", state="active")
    executor = LambdaAutomationExecutor(db)
    res = executor.execute_action("lambda-test-func-1", "RESIZE_MEMORY", "operator-1", "MANUAL")
    
    assert res["status"] == "SUCCESS"
    log = db.query(AutomationAuditLog).filter(AutomationAuditLog.instance_id == "lambda-test-func-1").first()
    assert log is not None
    assert log.status == "SUCCESS"


def test_execute_generic_action_exception_unbound_local_safety(db, monkeypatch):
    """
    Verifies that if db.query raises an exception at the start of _execute_generic_action,
    the exception is handled safely and does not raise an UnboundLocalError when resolving
    the 'decision' variable in the except block.
    """
    from app.automation.automation_engine import _execute_generic_action
    
    # Mock db.query to raise an exception
    def mock_query(*args, **kwargs):
        raise ValueError("Simulated DB connection failure")
        
    monkeypatch.setattr(db, "query", mock_query)
    
    res = _execute_generic_action("i-some-instance", "STOP", "operator-1", db, "MANUAL")
    
    assert res["status"] == "FAILED"
    assert "Simulated DB connection failure" in res["reason"]


def test_execute_generic_action_rollback_on_failure(db, monkeypatch):
    """
    Verifies that if an executor raises an exception, the transaction is rolled back.
    """
    from app.automation.automation_engine import _execute_generic_action, execute_instance_stop
    from app.models import OptimizationDecision, PolicyEvaluation, CloudResource
    
    make_resource(db, "i-test-rollback-1", resource_type="ec2", state="running")
    
    # Create active decision
    dec = OptimizationDecision(
        instance_id="i-test-rollback-1",
        decision="Recommend Stop",
        rank_priority=1,
        rank_order=1,
        rationale="{}",
        is_active=True,
        is_primary=True,
        is_policy_compliant=True,
        estimated_monthly_savings=100.0,
        confidence_score=0.90,
        risk_level="Low"
    )
    db.add(dec)
    db.flush()
    
    # Create approved policy evaluation
    policy_eval = PolicyEvaluation(
        decision_id=dec.id,
        status="Approved",
        reason="Allowed"
    )
    db.add(policy_eval)
    db.commit()
    
    # Mock executor execute_action to fail
    from app.automation.automation_engine import EC2AutomationExecutor
    def mock_execute_action(self, resource_id, action, operator, execution_type):
        # Modify resource state, which should be rolled back on exception
        res = db.query(CloudResource).filter(CloudResource.resource_id == resource_id).first()
        res.state = "stopped"  # Dirty state
        raise RuntimeError("AWS API Connection Timeout")
        
    monkeypatch.setattr(EC2AutomationExecutor, "execute_action", mock_execute_action)
    
    # Trigger execution
    res = execute_instance_stop("i-test-rollback-1", "operator-1", db, "MANUAL")
    
    assert res["status"] == "FAILED"
    
    # Verify rollback: resource state should still be "running", not "stopped"
    db.rollback() # Ensure local session sync
    resource = db.query(CloudResource).filter(CloudResource.resource_id == "i-test-rollback-1").first()
    assert resource.state == "running"

