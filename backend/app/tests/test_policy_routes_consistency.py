import unittest
import os
from unittest.mock import patch

# Set environment variables for testing before importing app
os.environ["FIREBASE_PROJECT_ID"] = "test-project"
os.environ["FIREBASE_CLIENT_EMAIL"] = "test-email@test.com"
os.environ["FIREBASE_PRIVATE_KEY"] = "test-private-key"
os.environ["APP_ENV"] = "development"

from fastapi.testclient import TestClient
from app.main import app
from app.database import SessionLocal
from app.models import PolicyEvaluation, OptimizationDecision, CloudResource, RecommendationFeedback, ExplanationSnapshot, AuthorizedUser
from app.policy.policy_engine import validate_decisions_against_policies

class TestPolicyRoutesConsistency(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.db = SessionLocal()

        # Ensure active authorized user exists
        user = self.db.query(AuthorizedUser).filter_by(email="navyachandukar@gmail.com").first()
        if not user:
            self.db.add(AuthorizedUser(email="navyachandukar@gmail.com", role="Admin", status="Active"))
            self.db.commit()

        # Clean up any leftover test resource from previous runs
        old_res = self.db.query(CloudResource).filter_by(resource_id="i-test-policy-1").first()
        if old_res:
            old_decs = self.db.query(OptimizationDecision).filter_by(instance_id="i-test-policy-1").all()
            for d in old_decs:
                self.db.query(RecommendationFeedback).filter_by(decision_id=d.id).delete()
                self.db.query(ExplanationSnapshot).filter_by(decision_id=d.id).delete()
                self.db.query(PolicyEvaluation).filter_by(decision_id=d.id).delete()
            self.db.query(OptimizationDecision).filter_by(instance_id="i-test-policy-1").delete()
            self.db.query(CloudResource).filter_by(resource_id="i-test-policy-1").delete()
            self.db.commit()

        # Setup test resource and decision that triggers Pending Approval
        self.resource = CloudResource(
            resource_id="i-test-policy-1",
            resource_type="ec2",
            resource_name="i-test-policy-1",
            state="running",
            region="us-east-1",
            tags={"Environment": "production"},
            service_metadata={"instance_type": "t3.medium"}
        )
        self.db.add(self.resource)
        self.db.commit()

        self.decision = OptimizationDecision(
            instance_id="i-test-policy-1",
            decision="Recommend Resize",
            rank_priority=1,
            rank_order=1,
            is_primary=True,
            is_policy_compliant=True,
            decision_score=0.85,
            decision_strategy_version="v1.0.0",
            estimated_monthly_savings=25.0,
            rationale="Test decision",
            confidence_score=0.9,
            risk_level="Low",
            is_active=True
        )
        self.db.add(self.decision)
        self.db.commit()

        # Run policy validation to populate PolicyEvaluation
        validate_decisions_against_policies(self.db)
        self.evaluation = self.db.query(PolicyEvaluation).filter_by(decision_id=self.decision.id).first()

    def tearDown(self):
        decs = self.db.query(OptimizationDecision).filter_by(instance_id="i-test-policy-1").all()
        for d in decs:
            self.db.query(RecommendationFeedback).filter_by(decision_id=d.id).delete()
            self.db.query(ExplanationSnapshot).filter_by(decision_id=d.id).delete()
            self.db.query(PolicyEvaluation).filter_by(decision_id=d.id).delete()
        self.db.query(OptimizationDecision).filter_by(instance_id="i-test-policy-1").delete()
        self.db.query(CloudResource).filter_by(resource_id="i-test-policy-1").delete()
        self.db.commit()
        self.db.close()

    @patch("app.auth.dependencies.auth.verify_id_token")
    def test_approve_updates_reason_and_status(self, mock_verify):
        """Issue 1: Verify operator approve updates status, reviewed_by, AND reason cleanly."""
        mock_verify.return_value = {"email": "navyachandukar@gmail.com"}
        self.assertEqual(self.evaluation.status, "Pending Approval")
        self.assertEqual(self.evaluation.reason, "Policy check completed: Decision requires operator approval review.")

        res = self.client.post(
            f"/policy/evaluations/{self.evaluation.id}/approve",
            headers={"Authorization": "Bearer mock-token"}
        )
        self.assertEqual(res.status_code, 200)

        # Refresh evaluation from DB
        self.db.refresh(self.evaluation)
        self.assertEqual(self.evaluation.status, "Approved")
        self.assertEqual(self.evaluation.reviewed_by, "Operator")
        self.assertEqual(self.evaluation.reason, "Manually approved by Operator review.")

    @patch("app.auth.dependencies.auth.verify_id_token")
    def test_reject_updates_reason_and_status(self, mock_verify):
        """Issue 1: Verify operator reject updates status, reviewed_by, AND reason cleanly."""
        mock_verify.return_value = {"email": "navyachandukar@gmail.com"}
        self.assertEqual(self.evaluation.status, "Pending Approval")

        res = self.client.post(
            f"/policy/evaluations/{self.evaluation.id}/reject",
            headers={"Authorization": "Bearer mock-token"}
        )
        self.assertEqual(res.status_code, 200)

        # Refresh evaluation from DB
        self.db.refresh(self.evaluation)
        self.assertEqual(self.evaluation.status, "Rejected")
        self.assertEqual(self.evaluation.reviewed_by, "Operator")
        self.assertEqual(self.evaluation.reason, "Manually rejected by Operator review.")

    @patch("app.auth.dependencies.auth.verify_id_token")
    def test_guardrail_rejects_reapproving_already_approved(self, mock_verify):
        """Issue 2: Verify approving an evaluation that is already Approved returns 400."""
        mock_verify.return_value = {"email": "navyachandukar@gmail.com"}
        # First approval
        res1 = self.client.post(
            f"/policy/evaluations/{self.evaluation.id}/approve",
            headers={"Authorization": "Bearer mock-token"}
        )
        self.assertEqual(res1.status_code, 200)

        # Second approval attempt should fail
        res2 = self.client.post(
            f"/policy/evaluations/{self.evaluation.id}/approve",
            headers={"Authorization": "Bearer mock-token"}
        )
        self.assertEqual(res2.status_code, 400)
        self.assertIn("Cannot approve evaluation", res2.json()["detail"])

    @patch("app.auth.dependencies.auth.verify_id_token")
    def test_guardrail_rejects_rejecting_already_approved(self, mock_verify):
        """Issue 2: Verify rejecting an evaluation that is already Approved returns 400."""
        mock_verify.return_value = {"email": "navyachandukar@gmail.com"}
        res1 = self.client.post(
            f"/policy/evaluations/{self.evaluation.id}/approve",
            headers={"Authorization": "Bearer mock-token"}
        )
        self.assertEqual(res1.status_code, 200)

        res2 = self.client.post(
            f"/policy/evaluations/{self.evaluation.id}/reject",
            headers={"Authorization": "Bearer mock-token"}
        )
        self.assertEqual(res2.status_code, 400)
        self.assertIn("Cannot reject evaluation", res2.json()["detail"])

    @patch("app.auth.dependencies.auth.verify_id_token")
    def test_guardrail_rejects_approving_blocked_evaluation(self, mock_verify):
        """Issue 2: Verify approving an evaluation with status 'Blocked' returns 400."""
        mock_verify.return_value = {"email": "navyachandukar@gmail.com"}
        # Manually set evaluation status to Blocked
        self.evaluation.status = "Blocked"
        self.evaluation.reason = "Blocked by Production Protection Policy"
        self.db.commit()

        res = self.client.post(
            f"/policy/evaluations/{self.evaluation.id}/approve",
            headers={"Authorization": "Bearer mock-token"}
        )
        self.assertEqual(res.status_code, 400)
        self.assertIn("Cannot approve evaluation", res.json()["detail"])

    @patch("app.auth.dependencies.auth.verify_id_token")
    def test_system_revalidation_preserves_operator_decisions(self, mock_verify):
        """Verify that system policy re-validation does not overwrite operator decisions."""
        mock_verify.return_value = {"email": "navyachandukar@gmail.com"}
        res = self.client.post(
            f"/policy/evaluations/{self.evaluation.id}/approve",
            headers={"Authorization": "Bearer mock-token"}
        )
        self.assertEqual(res.status_code, 200)

        # Trigger policy re-validation
        validate_decisions_against_policies(self.db)
        self.db.refresh(self.evaluation)

        self.assertEqual(self.evaluation.status, "Approved")
        self.assertEqual(self.evaluation.reviewed_by, "Operator")
        self.assertEqual(self.evaluation.reason, "Manually approved by Operator review.")

if __name__ == "__main__":
    unittest.main()
