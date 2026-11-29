import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend")))

from app.database import SessionLocal
from app.models import CloudResource, ProcessedMetric, OptimizationCandidate, OptimizationDecision, PolicyEvaluation
from app.preprocessing.data_processor import preprocess_raw_telemetry
from app.rules.rule_evaluator import evaluate_business_rules
from app.decision.decision_engine import generate_remediation_decisions
from app.policy.policy_engine import validate_decisions_against_policies
from app.analytics.data_processor import predict_idle_probability

def main():
    db = SessionLocal()
    try:
        print("--- 1. PREPROCESSING ---")
        prep = preprocess_raw_telemetry(db)
        print("Preprocessing:", prep)
        
        print("\n--- 2. RULE ENGINE ---")
        rules = evaluate_business_rules(db)
        print("Rules:", rules)
        
        print("\n--- 3. DECISION ENGINE ---")
        dec = generate_remediation_decisions(db)
        print("Decisions:", dec)
        
        print("\n--- 4. POLICY ENGINE ---")
        pol = validate_decisions_against_policies(db)
        print("Policies:", pol)
        
        real_ids = ["i-0c4be6217a0dfbb57", "i-0238a72b4d3008c6d", "i-07c687f4ec385abf4"]
        
        print("\n" + "="*60)
        print("REAL EC2 INSTANCES POST-FIX RESULTS")
        print("="*60)
        
        for inst_id in real_ids:
            print(f"\nRESOURCE: {inst_id}")
            res = db.query(CloudResource).filter(CloudResource.resource_id == inst_id).first()
            if not res:
                continue
            print(f"State: {res.state} | Type: {res.resource_type} | Region: {res.region} | InstType: {res.service_metadata.get('instance_type')}")
            
            # Active Rule Candidate
            cand = db.query(OptimizationCandidate).filter(
                OptimizationCandidate.instance_id == inst_id,
                OptimizationCandidate.is_active == True
            ).first()
            if cand:
                print(f"Rule Fired: '{cand.rule_name}' (Severity: {cand.severity}) -> Reason: {cand.finding_reason}")
            else:
                print(f"Rule Fired: NONE (Utilization within normal baseline limits)")
                
            # ML Assessment
            p_metrics = db.query(ProcessedMetric).filter(ProcessedMetric.instance_id == inst_id).all()
            idle_prob = predict_idle_probability(p_metrics)
            print(f"ML Idle Probability: {idle_prob}%")
            
            # All Candidates
            decs = db.query(OptimizationDecision).filter(
                OptimizationDecision.instance_id == inst_id
            ).order_by(OptimizationDecision.rank_order.asc()).all()
            
            print(f"All Decision Candidates ({len(decs)}):")
            for d in decs:
                active_str = "PRIMARY & ACTIVE" if d.is_active else ("POLICY COMPLIANT" if d.is_policy_compliant else "EXCLUDED")
                print(f"  - Rank {d.rank_order}: Action='{d.decision}' | Score={d.decision_score} | Savings=${d.estimated_monthly_savings}/mo | Status={active_str}")
                print(f"    Rationale: {d.rationale}")
                
            # Active Decision
            active_d = db.query(OptimizationDecision).filter(
                OptimizationDecision.instance_id == inst_id,
                OptimizationDecision.is_active == True
            ).first()
            if active_d:
                p_eval = db.query(PolicyEvaluation).filter(PolicyEvaluation.decision_id == active_d.id).first()
                print(f"Final Active Recommendation: '{active_d.decision}'")
                print(f"  Score: {active_d.decision_score} | Savings: ${active_d.estimated_monthly_savings}/mo")
                print(f"  Policy Status: {p_eval.status if p_eval else 'None'} | Policy Reason: {p_eval.reason if p_eval else 'None'}")
    finally:
        db.close()

if __name__ == "__main__":
    main()
