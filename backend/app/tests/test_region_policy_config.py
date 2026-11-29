import os
import pytest
from app.config import settings
from app.policy.policy_engine import is_action_policy_eligible, validate_decisions_against_policies
from app.models import CloudResource, EC2Instance, OptimizationDecision, PolicyEvaluation

class DummyResource:
    def __init__(self, region, tags=None, resource_type="ec2", instance_type="m5.large"):
        self.region = region
        self.tags = tags or {}
        self.resource_type = resource_type
        self.instance_type = instance_type

def test_configured_regions_allowed(monkeypatch):
    monkeypatch.setenv("ALLOWED_REGIONS", "us-east-1,us-west-2,ap-southeast-2")
    
    res_sydney = DummyResource(region="ap-southeast-2")
    res_us = DummyResource(region="us-east-1")
    
    assert is_action_policy_eligible(res_sydney, "Recommend Stop") is True
    assert is_action_policy_eligible(res_us, "Recommend Stop") is True

def test_non_configured_regions_blocked(monkeypatch):
    monkeypatch.setenv("ALLOWED_REGIONS", "us-east-1,us-west-2")
    
    res_sydney = DummyResource(region="ap-southeast-2")
    res_eu = DummyResource(region="eu-west-1")
    
    assert is_action_policy_eligible(res_sydney, "Recommend Stop") is False
    assert is_action_policy_eligible(res_eu, "Recommend Stop") is False

def test_configuration_change_respected(monkeypatch):
    # Initial state: ap-south-1 not allowed
    monkeypatch.setenv("ALLOWED_REGIONS", "us-east-1")
    res_mumbai = DummyResource(region="ap-south-1")
    assert is_action_policy_eligible(res_mumbai, "Recommend Stop") is False
    
    # Update env dynamically
    monkeypatch.setenv("ALLOWED_REGIONS", "us-east-1,ap-south-1")
    assert is_action_policy_eligible(res_mumbai, "Recommend Stop") is True

def test_smallest_instance_type_resize_protection():
    res_micro = DummyResource(region="us-east-1", instance_type="t3.micro")
    res_large = DummyResource(region="us-east-1", instance_type="m5.large")
    
    # Recommend Resize on t3.micro is ineligible
    assert is_action_policy_eligible(res_micro, "Recommend Resize") is False
    # Recommend Resize on m5.large is eligible
    assert is_action_policy_eligible(res_large, "Recommend Resize") is True
