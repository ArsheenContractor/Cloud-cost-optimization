import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend")))

from app.database import SessionLocal
from app.collector.aws_collector import sync_aws_data
from app.preprocessing.data_processor import preprocess_raw_telemetry
from app.rules.rule_evaluator import evaluate_business_rules
from app.decision.scoring_engine import generate_and_score_all_actions
from app.models import CloudResource, OptimizationCandidate, OptimizationDecision

def main():
    db = SessionLocal()
    try:
        print("1. Running AWS Collector Live Sync...")
        sync_aws_data(db)
        
        print("\n2. Running Rule Engine Evaluation...")
        rule_res = evaluate_business_rules(db)
        print(f"   Candidates Flagged: {rule_res}")
        
        print("\n" + "="*70)
        print("EVIDENCE COVERAGE & PROVISIONAL FINDINGS VERIFICATION")
        print("="*70)
        
        real_ids = ["i-0c4be6217a0dfbb57", "i-0238a72b4d3008c6d", "i-07c687f4ec385abf4"]
        for res_id in real_ids:
            res = db.query(CloudResource).filter(CloudResource.resource_id == res_id).first()
            cand = db.query(OptimizationCandidate).filter(
                OptimizationCandidate.instance_id == res_id,
                OptimizationCandidate.is_active == True
            ).first()
            dec = db.query(OptimizationDecision).filter(
                OptimizationDecision.instance_id == res_id,
                OptimizationDecision.is_active == True,
                OptimizationDecision.is_primary == True
            ).first()
            
            print(f"\nResource ID: {res_id}")
            print(f"  AWS Launch Time: {res.launch_time}")
            print(f"  Candidate Rule Fired: '{cand.rule_name if cand else 'None'}'")
            print(f"  Rule Severity: '{cand.severity if cand else 'None'}'")
            print(f"  Finding Reason: '{cand.finding_reason if cand else 'None'}'")
            
            decs = generate_and_score_all_actions(db, res)
            for dec in decs:
                if dec.is_primary:
                    s_details = dec.scoring_details or {}
                    factors = s_details.get("factors", {})
                    print(f"  Active Primary Decision: '{dec.decision}' | Score={dec.decision_score} | Savings=${dec.estimated_monthly_savings}/mo")
                    print(f"    Confidence Factor Details: C_ML={factors.get('C_ML')}, C_telemetry={factors.get('C_telemetry')}, F_confidence={factors.get('decision_confidence')}")
                    print(f"    Rationale: {dec.rationale}")

    finally:
        db.close()

if __name__ == "__main__":
    main()
