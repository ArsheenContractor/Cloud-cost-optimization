"""
Shared pytest fixtures for Decision / Policy / Automation engine tests.

Uses a throwaway SQLite file per test session so these tests never touch
the real development/production database. Each test function gets a fresh
transaction-scoped session that is rolled back at teardown, so tests do not
leak state into one another.
"""
import os
import tempfile
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app import models  # noqa: F401  (ensures all models are registered on Base.metadata)


from app.config import settings


@pytest.fixture(autouse=True)
def force_mock_aws_mode(monkeypatch):
    """Ensure all unit tests execute in mock mode so they do not attempt real AWS API calls."""
    monkeypatch.setattr(settings, "AWS_ACCESS_KEY_ID", "mock_aws_key")
    monkeypatch.setattr(settings, "AWS_SECRET_ACCESS_KEY", "mock_aws_secret")
    monkeypatch.setattr(settings, "is_aws_mock_mode", lambda: True)


@pytest.fixture(scope="session")
def engine():
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    test_engine = create_engine(f"sqlite:///{path}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=test_engine)
    yield test_engine
    test_engine.dispose()
    os.remove(path)


@pytest.fixture()
def db(engine):
    """A fresh session per test, with all tables cleared before the test runs."""
    Session = sessionmaker(bind=engine)
    session = Session()

    # Clear all tables before each test so tests are independent of each other.
    for table in reversed(Base.metadata.sorted_tables):
        session.execute(table.delete())
    session.commit()

    yield session
    session.close()


def make_resource(db, resource_id, resource_type="ec2", region="us-east-1",
                   environment="production", state="running", service_metadata=None):
    """Helper: insert a minimal CloudResource row for use in tests."""
    from app.models import CloudResource
    resource = CloudResource(
        resource_id=resource_id,
        resource_type=resource_type,
        resource_name=resource_id,
        state=state,
        region=region,
        tags={"Environment": environment},
        service_metadata=service_metadata or {"instance_type": "t3.medium"},
    )
    db.add(resource)
    db.commit()
    db.refresh(resource)
    return resource


def make_decision(db, instance_id, decision="Recommend Stop", is_active=True,
                   estimated_monthly_savings=30.0, is_primary=True):
    """Helper: insert a minimal OptimizationDecision row for use in tests."""
    from app.models import OptimizationDecision
    dec = OptimizationDecision(
        instance_id=instance_id,
        decision=decision,
        rank_priority=1,
        rank_order=1,
        is_primary=is_primary,
        is_policy_compliant=True,
        decision_score=0.9,
        decision_strategy_version="v1.0.0",
        estimated_monthly_savings=estimated_monthly_savings,
        rationale="Test fixture decision.",
        confidence_score=0.9,
        risk_level="Low",
        is_active=is_active,
    )
    db.add(dec)
    db.commit()
    db.refresh(dec)
    return dec