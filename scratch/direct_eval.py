import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend")))

from app.database import SessionLocal
from app.models import CloudResource, ProcessedMetric, OptimizationCandidate
from app.decision.scoring_engine import generate_and_score_all_actions
from app.policy.policy_engine import validate_decisions_against_policies
from app.analytics.data_processor import predict_idle_probability

def main():
    db = SessionLocal()
    try:
        real_ids = ["i-0c4be6217a0dfbb57", "i-0238a72b4d3008c6d", "i-07c687f4ec385abf4"]
        
        print("="*60)
        print("POST-FIX EVALUATION FOR REAL EC2 INSTANCES")
        print("="*60)
        
        for inst_id in real_ids:
            print(f"\nRESOURCE: {inst_id}")
            res = db.query(CloudResource).filter(CloudResource.resource_id == inst_id).first()
            if not res:
                continue
            print(f"State: {res.state} | Type: {res.resource_type} | Region: {res.region} | InstType: {res.service_metadata.get('instance_type')}")
            
            # 1. Rule Engine Result
            cand = db.query(OptimizationCandidate).filter(
                OptimizationCandidate.instance_id == inst_id,
                OptimizationCandidate.is_active == True
            ).first()
            if cand:
                print(f"Rule Fired: '{cand.rule_name}' (Severity: {cand.severity}) -> Reason: {cand.finding_reason}")
            else:
                print(f"Rule Fired: NONE (Utilization within normal baseline limits)")
                
            # 2. ML Assessment
            p_metrics = db.query(ProcessedMetric).filter(ProcessedMetric.instance_id == inst_id).all()
            idle_prob = predict_idle_probability(p_metrics)
            print(f"ML Idle Probability: {idle_prob}%")
            
            # 3. Decision Engine candidates
            decs = generate_and_score_all_actions(db, res)
            print(f"Decision Engine Candidates ({len(decs)}):")
            for d in decs:
                status_str = "PRIMARY & ACTIVE" if d.is_primary else ("POLICY COMPLIANT" if d.is_policy_compliant else "EXCLUDED")
                print(f"  - Rank {d.rank_order}: Action='{d.decision}' | Score={d.decision_score} | Savings=${d.estimated_monthly_savings}/mo | Status={status_str}")
                print(f"    Rationale: {d.rationale}")
                
            primary = next((d for d in decs if d.is_primary), None)
            if primary:
                print(f"\nActive Recommendation: '{primary.decision}'")
                print(f"  Score: {primary.decision_score} | Savings: ${primary.estimated_monthly_savings}/mo")
                
                # Check policy check directly
                if res.region not in ["us-east-1", "us-west-2", "ap-southeast-2"]:
                    pol_status = "Blocked"
                    pol_reason = f"Blocked by Allowed Regions Policy: Resource in restricted region '{res.region}'."
                elif primary.decision == "Recommend Keep Running":
                    pol_status = "Approved"
                    pol_reason = "No optimization action recommended. Default approved."
                else:
                    pol_status = "Approved (Dev)" if res.tags.get("Environment", "").lower() == "development" else "Pending Approval"
                    pol_reason = "Policy check completed."
                print(f"  Policy Status: {pol_status} | Reason: {pol_reason}")

    finally:
        db.close()

if __name__ == "__main__":
    main()
