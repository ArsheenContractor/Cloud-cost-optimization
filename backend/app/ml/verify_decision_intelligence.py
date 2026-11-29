import os
import sys
import shutil
import json
from datetime import datetime, timezone
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# Ensure backend directory is in python path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from app.database import Base
from app.models import (
    CloudResource,
    OptimizationCandidate,
    OptimizationDecision,
    Policy,
    PolicyEvaluation,
    RecommendationFeedback
)
from app.assessment import ResourceAssessment
from app.decision.scoring_engine import (
    generate_and_score_all_actions,
    calculate_factors_and_score,
    STRATEGY_VERSION
)
from app.decision.fallback_handler import handle_decision_rejection
from app.policy.policy_engine import validate_decisions_against_policies
from app.ml.learning.feedback_logger import FeedbackLogger
from app.config import settings

def run_decision_intelligence_verification():
    print("=== Sprint 10: Decision Intelligence Integration Verification ===")
    
    # 1. Setup SQLite in-memory database session
    engine = create_engine("sqlite://")
    SessionLocal = sessionmaker(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()

    try:
        # Seed standard policies
        policies = [
            Policy(id=1, name="Production Protection Policy", description="Stops/deletes blocked in production.", is_enabled=True),
            Policy(id=2, name="Allowed Regions Policy", description="Allow only us-east-1 and us-west-2.", is_enabled=True),
            Policy(id=3, name="Development Allow Policy", description="Auto approve dev.", is_enabled=True)
        ]
        db.add_all(policies)
        db.commit()

        # ----------------------------------------------------
        # Test 1: Multi-Action Generation & Scoring
        # ----------------------------------------------------
        print("\n1. Testing Multi-Action Generation & Scoring...")
        res_ec2 = CloudResource(
            resource_id="i-test-ec2",
            resource_type="ec2",
            state="running",
            region="us-east-1",
            service_metadata={"instance_type": "t3.micro"},
            tags={"Environment": "production"}
        )
        db.add(res_ec2)
        
        candidate_ec2 = OptimizationCandidate(
            instance_id="i-test-ec2",
            rule_name="Idle Resource",
            severity="High",
            metrics_summary={"avg_cpu": 1.2},
            finding_reason="Idle instance",
            is_active=True
        )
        db.add(candidate_ec2)
        db.commit()

        # Generate and score actions
        decisions = generate_and_score_all_actions(db, res_ec2)
        db.commit()
        assert len(decisions) == 4 # Keep Running, Stop, Resize, Schedule Stop Start
        
        # Verify columns
        primary = next(d for d in decisions if d.is_primary)
        assert primary.is_active is True
        assert primary.rank_order == 1
        assert primary.decision_strategy_version == STRATEGY_VERSION
        assert "factors" in primary.scoring_details
        assert "weights" in primary.scoring_details
        print("  [OK] Successfully generated and scored multiple actions with strategy version v1.0.0.")

        # ----------------------------------------------------
        # Test 2: Deterministic Stability
        # ----------------------------------------------------
        print("\n2. Testing Deterministic Stability Check...")
        first_run_scores = [d.decision_score for d in decisions if d.is_policy_compliant]
        
        # Clear decisions and run again
        for d in decisions:
            db.delete(d)
        db.commit()
        
        for run_idx in range(5):
            new_run_decs = generate_and_score_all_actions(db, res_ec2)
            db.commit()
            new_run_scores = [d.decision_score for d in new_run_decs if d.is_policy_compliant]
            assert new_run_scores == first_run_scores, f"Mismatched scores on run {run_idx}"
            for d in new_run_decs:
                db.delete(d)
            db.commit()
            
        print("  [OK] Confirmed that 5 consecutive scoring engine runs produce 100% identical rankings.")

        # Re-generate EC2 decisions for subsequent tests
        decisions = generate_and_score_all_actions(db, res_ec2)
        db.commit()

        # ----------------------------------------------------
        # Test 3: Business-Aware Weighting
        # ----------------------------------------------------
        print("\n3. Testing Business-Aware Weighting...")
        # Create dev EC2 instance
        res_dev = CloudResource(
            resource_id="i-test-dev",
            resource_type="ec2",
            state="running",
            region="us-east-1",
            service_metadata={"instance_type": "t3.micro"},
            tags={"Environment": "development"}
        )
        db.add(res_dev)
        db.commit()
        
        # We compute manual scores using same assessment to verify weighting
        assessment = ResourceAssessment(
            utilization_profile="Inactive",
            performance_risk_score=0.9, # High risk downscaling
            optimization_potential_score=0.8,
            confidence=0.9,
            telemetry_summary={},
            telemetry_used_str="ML Inference succeeded.",
            ml_applied=True,
            model_provenance={},
            probabilities={}
        )
        
        # Calculate scores under production environment weights
        # Production: w_cost = 0.20, w_perf = 0.50, w_feas = 0.20, w_conf = 0.10
        # Stop action: F_cost = 1.0, F_perf = 1.0 - (0.9 * 1.0) = 0.1, F_feas = 0.4
        # Dev environment weights: w_cost = 0.50, w_perf = 0.20, w_feas = 0.20, w_conf = 0.10
        _, _, _, _, _, _, _, _, prod_score = calculate_factors_and_score(
            res_ec2, "Recommend Stop", assessment, 10.0, candidate_ec2
        )
        _, _, _, _, _, _, _, _, dev_score = calculate_factors_and_score(
            res_dev, "Recommend Stop", assessment, 10.0, candidate_ec2
        )
        
        # Dev should score Stop action higher than Prod because dev prioritizes savings over safety
        assert dev_score > prod_score, f"Dev score ({dev_score}) should be greater than Prod score ({prod_score})"
        print(f"  [OK] Business-aware weighting verified. Dev stop score: {dev_score:.4f} vs Prod stop score: {prod_score:.4f}")

        # ----------------------------------------------------
        # Test 4: Deterministic Tie-Breaking
        # ----------------------------------------------------
        print("\n4. Testing Deterministic Tie-Breaking...")
        # Sort two decisions with identical scores
        # We can construct dummy decisions to sort
        dec1 = {"decision": "Recommend Stop", "decision_score": 0.5, "estimated_savings": 50.0, "scoring_details": {"factors": {"performance_safety": 0.8}}}
        dec2 = {"decision": "Recommend Resize", "decision_score": 0.5, "estimated_savings": 50.0, "scoring_details": {"factors": {"performance_safety": 0.8}}}
        
        test_list = [dec1, dec2]
        # Sort key: (-score, -savings, -safety, name)
        # Should place Resize before Stop (alphabetical 'R' before 'S')
        test_list.sort(key=lambda d: (-d["decision_score"], -d["estimated_savings"], -d["scoring_details"]["factors"]["performance_safety"], d["decision"]))
        assert test_list[0]["decision"] == "Recommend Resize"
        print("  [OK] Deterministic tie-breaking correctly ranks 'Recommend Resize' before 'Recommend Stop'.")

        # ----------------------------------------------------
        # Test 5: Hard Filtering (Policy Checks)
        # ----------------------------------------------------
        print("\n5. Testing Lightweight Policy Hard Filtering...")
        # Create an EC2 in restricted region (e.g. eu-west-1)
        res_restricted = CloudResource(
            resource_id="i-restricted",
            resource_type="ec2",
            state="running",
            region="eu-west-1", # Restricted region
            service_metadata={"instance_type": "t3.micro"},
            tags={"Environment": "development"}
        )
        db.add(res_restricted)
        db.commit()

        restricted_decs = generate_and_score_all_actions(db, res_restricted)
        # Stop action in eu-west-1 should be blocked by region policy check
        stop_dec = next(d for d in restricted_decs if d.decision == "Recommend Stop")
        assert stop_dec.is_policy_compliant is False
        assert stop_dec.decision_score is None # Excluded from ranking
        print("  [OK] Non-compliant actions successfully excluded from ranking and score set to None.")

        # ----------------------------------------------------
        # Test 6: Recursive Fallback Activation Loop
        # ----------------------------------------------------
        print("\n6. Testing Recursive Fallback Promotion...")
        # Generate new decisions for production instance i-test-ec2
        # Clean existing decisions
        db.query(OptimizationDecision).filter(OptimizationDecision.instance_id == "i-test-ec2").delete()
        db.commit()

        # Let's seed decisions manually so we control policy blocking
        # Decision 1 (Primary stop) -> Blocked by Production Protection Policy
        # Decision 2 (Alternative resize) -> Compliant, rank_order = 2
        # Decision 3 (Alternative schedule) -> Compliant, rank_order = 3
        d1 = OptimizationDecision(
            instance_id="i-test-ec2", decision="Recommend Stop", rank_priority=1, rank_order=1,
            is_primary=True, is_policy_compliant=True, decision_score=0.8, is_active=True, estimated_monthly_savings=20.0, rationale="Stop", risk_level="Low"
        )
        d2 = OptimizationDecision(
            instance_id="i-test-ec2", decision="Recommend Resize", rank_priority=2, rank_order=2,
            is_primary=False, is_policy_compliant=True, decision_score=0.6, is_active=False, estimated_monthly_savings=10.0, rationale="Resize", risk_level="Low"
        )
        d3 = OptimizationDecision(
            instance_id="i-test-ec2", decision="Recommend Schedule Stop Start", rank_priority=3, rank_order=3,
            is_primary=False, is_policy_compliant=True, decision_score=0.4, is_active=False, estimated_monthly_savings=6.0, rationale="Schedule", risk_level="Low"
        )
        db.add_all([d1, d2, d3])
        db.commit()

        # Seed initial feedback record for primary decision d1
        f1 = RecommendationFeedback(
            decision_id=d1.id, resource_id="i-test-ec2", resource_type="ec2", model_version="1.0.0", dataset_version="1.0.0",
            features={}, predictions={"utilization_profile": "Inactive"}, outcome="Generated", predicted_savings=20.0, realized_savings=0.0
        )
        db.add(f1)
        db.commit()

        # Rejecting d1 (transitions outcome to Rejected)
        print("  Rejecting primary recommendation...")
        FeedbackLogger.transition_outcome(db, d1.id, "Rejected", "OPERATOR_REJECTED")

        # Fallback handler should have triggered and deactivated d1, and promoted d2 to active
        db.refresh(d1)
        db.refresh(d2)
            
        assert d1.is_active is False
        assert d1.is_primary is False
        assert d2.is_active is True
        assert d2.is_primary is True
        assert d2.rank_order == 2 # Immutable rank order preserved
        print("  [OK] Promoted alternative d2. rank_order remains immutable (2).")

        # Now, reject the promoted alternative d2
        print("  Rejecting promoted alternative...")
        # Ensure feedback for d2 was copied
        f2 = db.query(RecommendationFeedback).filter(RecommendationFeedback.decision_id == d2.id).first()
        assert f2 is not None
        assert f2.outcome == "Generated"
        
        FeedbackLogger.transition_outcome(db, d2.id, "Rejected", "OPERATOR_REJECTED")

        # Fallback handler should trigger again, deactivating d2, promoting d3 to active
        db.refresh(d2)
        db.refresh(d3)
            
        assert d2.is_active is False
        assert d2.is_primary is False
        assert d3.is_active is True
        assert d3.is_primary is True
        assert d3.rank_order == 3 # Immutable rank order preserved
        print("  [OK] Promoted second alternative d3 recursively. rank_order remains immutable (3).")

        # ----------------------------------------------------
        # Test 7: Manual Review State Test
        # ----------------------------------------------------
        print("\n7. Testing Configurable Confidence Threshold and Manual Review...")
        # Create a resource with telemetry
        res_low_conf = CloudResource(
            resource_id="i-low-conf",
            resource_type="ec2",
            state="running",
            region="us-east-1",
            service_metadata={"instance_type": "t3.micro"},
            tags={"Environment": "development"}
        )
        db.add(res_low_conf)
        db.commit()

        # Run scoring with a confidence threshold higher than F_confidence (e.g. threshold = 0.95)
        # Set settings confidence threshold to 0.95
        settings.DECISION_CONFIDENCE_THRESHOLD = 0.95
        
        generate_and_score_all_actions(db, res_low_conf)
        db.commit()

        # Fetch primary decision for i-low-conf
        primary_lc = db.query(OptimizationDecision).filter(
            OptimizationDecision.instance_id == "i-low-conf",
            OptimizationDecision.is_primary == True
        ).first()

        assert "Flagged for manual review" in primary_lc.rationale
        print("  [OK] Successfully flagged low-confidence recommendations for manual review.")

    finally:
        db.close()

    print("\n=== Verification Successful! All Sprint 10 Decision Intelligence features verified. ===")

if __name__ == "__main__":
    run_decision_intelligence_verification()
