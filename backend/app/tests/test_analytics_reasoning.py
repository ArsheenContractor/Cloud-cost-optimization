import unittest
import os
from datetime import datetime, timedelta, timezone

# Set environment variables for testing before importing app
os.environ["FIREBASE_PROJECT_ID"] = "test-project"
os.environ["FIREBASE_CLIENT_EMAIL"] = "test-email@test.com"
os.environ["FIREBASE_PRIVATE_KEY"] = "test-private-key"
os.environ["APP_ENV"] = "development"

from app.analytics.reasoning_generator import (
    generate_resource_analytics_reasoning,
    generate_system_analytics_reasoning
)

class _MockMetric:
    def __init__(self, timestamp, cpu_utilization=5.0, network_total_mb=10.0, is_idle=True):
        self.timestamp = timestamp
        self.cpu_utilization = cpu_utilization
        self.network_total_mb = network_total_mb
        self.is_idle = is_idle

class TestAnalyticsReasoning(unittest.TestCase):
    def test_established_high_idle_reasoning(self):
        """Verify reasoning output for established history (>12h) with high idle probability."""
        now = datetime.now(timezone.utc)
        metrics = [_MockMetric(now - timedelta(hours=i), cpu_utilization=1.5, is_idle=True) for i in range(24)]

        cpu_forecast = [
            {"timestamp": now + timedelta(hours=1), "cpu_predicted": 1.50},
            {"timestamp": now + timedelta(hours=4), "cpu_predicted": 1.30}
        ]
        anomalies = []

        reasoning = generate_resource_analytics_reasoning(
            metrics=metrics,
            resource_type="ec2",
            state="running",
            idle_prob=95.0,
            cpu_forecast=cpu_forecast,
            anomalies=anomalies,
            base_monthly_cost=30.37,
            predicted_monthly_cost=0.0,
            active_ratio=0.0
        )

        self.assertFalse(reasoning["is_provisional"])
        self.assertIn("Established (24 hours", reasoning["observation_status"])
        self.assertIn("overall_assessment", reasoning)
        self.assertIn("Sustained underutilization observed over 24h", reasoning["overall_assessment"])
        self.assertIn("High idle probability (95.00%)", reasoning["summary"])
        self.assertIn("95.00% of recent telemetry intervals", reasoning["idle_analysis"])
        self.assertIn("0 statistical anomalies", reasoning["risk_analysis"])

    def test_provisional_telemetry_reasoning(self):
        """Verify reasoning output explicitly flags provisional observation window (<12h)."""
        now = datetime.now(timezone.utc)
        metrics = [_MockMetric(now - timedelta(hours=i), cpu_utilization=2.0, is_idle=True) for i in range(5)]

        cpu_forecast = [
            {"timestamp": now + timedelta(hours=1), "cpu_predicted": 2.0},
            {"timestamp": now + timedelta(hours=4), "cpu_predicted": 2.0}
        ]

        reasoning = generate_resource_analytics_reasoning(
            metrics=metrics,
            resource_type="ec2",
            state="running",
            idle_prob=80.0,
            cpu_forecast=cpu_forecast,
            anomalies=[],
            base_monthly_cost=30.37,
            predicted_monthly_cost=5.0,
            active_ratio=0.2
        )

        self.assertTrue(reasoning["is_provisional"])
        self.assertIn("Provisional (5 hours", reasoning["observation_status"])
        self.assertIn("[Provisional Telemetry]", reasoning["overall_assessment"])
        self.assertIn("[Provisional - 5h Window]", reasoning["summary"])

    def test_high_risk_and_anomalies_reasoning(self):
        """Verify reasoning output for active load with spike anomalies."""
        now = datetime.now(timezone.utc)
        metrics = [_MockMetric(now - timedelta(hours=i), cpu_utilization=85.0, is_idle=False) for i in range(24)]

        cpu_forecast = [
            {"timestamp": now + timedelta(hours=1), "cpu_predicted": 80.0},
            {"timestamp": now + timedelta(hours=4), "cpu_predicted": 95.0}
        ]
        anomalies = [
            {"id": 1, "type": "Spike", "z_score": 2.8},
            {"id": 2, "type": "Spike", "z_score": 3.1}
        ]

        reasoning = generate_resource_analytics_reasoning(
            metrics=metrics,
            resource_type="ec2",
            state="running",
            idle_prob=5.0,
            cpu_forecast=cpu_forecast,
            anomalies=anomalies,
            base_monthly_cost=30.37,
            predicted_monthly_cost=30.37,
            active_ratio=1.0
        )

        self.assertFalse(reasoning["is_provisional"])
        self.assertIn("Active workload execution with 2 detected anomalies", reasoning["overall_assessment"])
        self.assertIn("Elevated performance risk; 2 utilization spike anomalies", reasoning["risk_analysis"])
        self.assertIn("increasing metric demand", reasoning["trend_analysis"])

    def test_stopped_resource_reasoning(self):
        """Verify reasoning output for stopped resource."""
        reasoning = generate_resource_analytics_reasoning(
            metrics=[],
            resource_type="ec2",
            state="stopped",
            idle_prob=100.0,
            cpu_forecast=[],
            anomalies=[],
            base_monthly_cost=30.37,
            predicted_monthly_cost=0.0,
            active_ratio=0.0
        )

        self.assertIn("currently in a 'stopped' state", reasoning["overall_assessment"])
        self.assertEqual(reasoning["risk_analysis"], "Zero operational performance risk while resource remains stopped/inactive.")

    def test_system_analytics_reasoning(self):
        """Verify system-level reasoning synthesis."""
        sys_reasoning = generate_system_analytics_reasoning(
            total_instances=10,
            running_instances=7,
            load_distribution={"Low": 120, "Moderate": 30, "High": 5},
            total_anomalies=3
        )

        self.assertIn("overall_assessment", sys_reasoning)
        self.assertIn("70.0% active instances", sys_reasoning["overall_assessment"])
        self.assertIn("120", sys_reasoning["utilization_overview"])
        self.assertIn("3 statistical anomalies", sys_reasoning["anomaly_overview"])

if __name__ == "__main__":
    unittest.main()
