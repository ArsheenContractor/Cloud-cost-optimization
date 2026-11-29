import os
import sys
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# Ensure backend dir is in path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend")))

from app.database import Base
from app.models import CloudResource, OptimizationCandidate, Policy, ExplanationSnapshot, OptimizationDecision
from app.decision.decision_engine import generate_remediation_decisions
from app.schemas import AssessmentSnapshotDTO
from app.services.explanation_snapshot_service import ExplanationSnapshotService
from app.routes.explainability import (
    get_recommendation_summary,
    get_recommendation_explanation,
    get_recommendation_shap,
    get_recommendation_alternatives,
    get_recommendation_timeline
)
from app.routes.audit import get_recommendation_audit

# Create Test Engine (SQLite in-memory)
engine = create_engine("sqlite://")
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def run_tests():
    print("=== Testing Sprint 11 Explainability & Audit API (Direct Functions Call) ===")
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    
    try:
        # Seed policies
        policies = [
            Policy(id=1, name="Production Protection Policy", description="Stops/deletes blocked in production.", is_enabled=True),
            Policy(id=2, name="Allowed Regions Policy", description="Allow only us-east-1 and us-west-2.", is_enabled=True)
        ]
        db.add_all(policies)
        
        # Seed resources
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
        
        # ----------------------------------------------------
        # Test Case 1: Rule Fallback Recommendation (No ML)
        # ----------------------------------------------------
        print("\n--- Test Case 1: Rule Fallback Snapshot ---")
        result = generate_remediation_decisions(db)
        print(f"Decisions generated: {result.get('decisions_generated')}")
        
        snapshots = db.query(ExplanationSnapshot).all()
        print(f"Total Explanation Snapshots: {len(snapshots)}")
        assert len(snapshots) == 1, "Snapshot was not created!"
        snap = snapshots[0]
        assert snap.resource_id == "i-test-ec2"
        assert snap.model_version == "fallback-rules"
        assert "contributions" in snap.shap_summary
        assert len(snap.shap_summary["contributions"]) == 0
        print("  [OK] Fallback snapshot successfully verified.")
        
        # Clean up database decisions and snapshots for Test Case 2
        db.query(ExplanationSnapshot).delete()
        db.query(OptimizationDecision).delete()
        db.commit()
        
        # ----------------------------------------------------
        # Test Case 2: ML-Applied Recommendation with SHAP
        # ----------------------------------------------------
        print("\n--- Test Case 2: ML-Applied Snapshot with SHAP ---")
        # Regenerate decisions
        from app.decision.scoring_engine import generate_and_score_all_actions
        new_decisions = generate_and_score_all_actions(db, res_ec2)
        db.commit()
        
        primary_dec = next((d for d in new_decisions if d.is_primary), None)
        assert primary_dec is not None
        
        # Simulate ML assessment and SHAP calculation inside DTO
        mock_features = {"cpu_util_mean": 1.2, "network_total_mb": 150.0}
        mock_shap = {
            "base_value": 0.45,
            "contributions": [
                {"feature_name": "cpu_util_mean", "actual_value": 1.2, "shap_contribution": 0.3},
                {"feature_name": "network_total_mb", "actual_value": 150.0, "shap_contribution": -0.1}
            ],
            "top_positive_contributors": [
                {"feature_name": "cpu_util_mean", "actual_value": 1.2, "shap_contribution": 0.3}
            ],
            "top_negative_contributors": [
                {"feature_name": "network_total_mb", "actual_value": 150.0, "shap_contribution": -0.1}
            ]
        }
        
        dto = AssessmentSnapshotDTO(
            features_snapshot=mock_features,
            shap_summary=mock_shap,
            model_version="1.0.0",
            prediction_confidence=0.92,
            prediction_metadata={"model_type": "xgboost"}
        )
        
        # Persist ML snapshot directly
        ExplanationSnapshotService.persist_snapshot(db, res_ec2, new_decisions, dto)
        db.commit()
        
        # Verify ML Snapshot in DB
        ml_snaps = db.query(ExplanationSnapshot).all()
        assert len(ml_snaps) == 1
        ml_snap = ml_snaps[0]
        assert ml_snap.model_version == "1.0.0"
        assert len(ml_snap.shap_summary["contributions"]) == 2
        print("  [OK] ML Snapshot created directly.")
        
        # Test Endpoint Route functions directly with ML Snapshot
        decision_id = ml_snap.decision_id
        
        # 1. Summary
        print(f"2. Testing get_recommendation_summary for decision {decision_id}")
        data = get_recommendation_summary(id=decision_id, db=db)
        print(f"  Summary output: {data}")
        assert data["resource_id"] == "i-test-ec2"
        assert data["expected_savings"] > 0
        assert data["model_version"] == "1.0.0"
        
        # 2. Explanation
        print(f"3. Testing get_recommendation_explanation for decision {decision_id}")
        data = get_recommendation_explanation(id=decision_id, db=db)
        print(f"  Explanation reasoning: {data['reasoning']}")
        assert data["decision_score_breakdown"] is not None
        
        # 3. SHAP
        print(f"4. Testing get_recommendation_shap for decision {decision_id}")
        data = get_recommendation_shap(id=decision_id, db=db)
        print(f"  SHAP base value: {data['shap_summary']['base_value']}")
        assert len(data['shap_summary']['contributions']) == 2
        assert data['shap_summary']['contributions'][0]['feature_name'] == 'cpu_util_mean'
        
        # 4. Alternatives
        print(f"5. Testing get_recommendation_alternatives for decision {decision_id}")
        data = get_recommendation_alternatives(id=decision_id, db=db)
        print(f"  Alternatives count: {len(data['alternative_rankings'])}")
        assert len(data['alternative_rankings']) > 0
        # Check that alternatives DO NOT duplicate features or full SHAP diagrams (simplified alternatives)
        for alt in data['alternative_rankings']:
            assert "shap_summary" not in alt
        
        # 5. Timeline
        print(f"6. Testing get_recommendation_timeline for decision {decision_id}")
        data = get_recommendation_timeline(id=decision_id, db=db)
        print(f"  Timeline events: {data['timeline']}")
        assert len(data['timeline']) == 1
        assert data['timeline'][0]['event'] == "Generated"
        
        # 6. Audit record
        print(f"7. Testing get_recommendation_audit for decision {decision_id}")
        data = get_recommendation_audit(id=decision_id, db=db)
        print(f"  Audit record resource ID: {data['resource']['resource_id']}")
        print(f"  Audit record realized ROI status: {data['realized_roi']['outcome_status']}")
        assert data["resource"]["resource_id"] == "i-test-ec2"
        assert data["realized_roi"]["outcome_status"] == "Generated"
        
        print("\n=== All Sprint 11 APIs and Snapshots Verified Successfully! ===")
        
    finally:
        db.close()

if __name__ == "__main__":
    run_tests()
