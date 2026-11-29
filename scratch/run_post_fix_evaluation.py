import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend")))

from app.database import SessionLocal
from app.models import CloudResource, TelemetryMetric, ProcessedMetric, OptimizationCandidate, OptimizationDecision, PolicyEvaluation
from app.collector.aws_collector import sync_aws_data
from app.preprocessing.data_processor import preprocess_raw_telemetry
from app.rules.rule_evaluator import evaluate_business_rules
from app.decision.decision_engine import generate_remediation_decisions
from app.policy.policy_engine import validate_decisions_against_policies
from app.analytics.data_processor import predict_idle_probability
from app.services.explanation_service import ExplanationService

def main():
    db = SessionLocal()
    try:
        print("=========================================================")
        print("1. RUNNING PREPROCESSING & PIPELINE EVALUATION ON REAL DATA")
        print("=========================================================")
        
        # Preprocessing (clean duplicates if any)
        prep_res = preprocess_raw_telemetry(db)
        print(f"Preprocessing result: {prep_res}")
        
        # Rule Engine
        rule_res = evaluate_business_rules(db)
        print(f"Rule engine result: {rule_res}")
        
        # Decision Engine
        dec_res = generate_remediation_decisions(db)
        print(f"Decision engine result: {dec_res}")
        
        # Policy Engine
        pol_res = validate_decisions_against_policies(db)
        print(f"Policy engine result: {pol_res}")
        
        real_ids = ["i-0c4be6217a0dfbb57", "i-0238a72b4d3008c6d", "i-07c687f4ec385abf4"]
        
        print("\n=========================================================")
        print("2. POST-FIX END-TO-END TRACE FOR REAL EC2 INSTANCES")
        print("=========================================================")
        
        for inst_id in real_ids:
            print(f"\n" + "-"*60)
            print(f"RESOURCE: {inst_id}")
            print("-"*60)
            
            res = db.query(CloudResource).filter(CloudResource.resource_id == inst_id).first()
            if not res:
                print("Resource not found!")
                continue
                
            print(f"Metadata: Type={res.resource_type}, State={res.state}, Region={res.region}, InstanceType={res.service_metadata.get('instance_type')}")
            
            # 1. Rule Engine Result
            candidate = db.query(OptimizationCandidate).filter(
                OptimizationCandidate.instance_id == inst_id,
                OptimizationCandidate.is_active == True
            ).first()
            if candidate:
                print(f"Rule Engine Result: FIRED rule '{candidate.rule_name}' (Severity: {candidate.severity})")
                print(f"  Reason: {candidate.finding_reason}")
            else:
                print(f"Rule Engine Result: NO active rule fired (Utilization within normal baseline limits)")
                
            # 2. ML Assessment
            p_metrics = db.query(ProcessedMetric).filter(ProcessedMetric.instance_id == inst_id).all()
            idle_prob = predict_idle_probability(p_metrics)
            print(f"ML Assessment: Idle Probability = {idle_prob}%")
            
            # 3. Decision Candidates & Exclusion Trace
            decisions = db.query(OptimizationDecision).filter(
                OptimizationDecision.instance_id == inst_id,
                OptimizationDecision.is_active == True
            ).all()
            
            # Also fetch all decisions for rank priority detail
            all_decs = db.query(OptimizationDecision).filter(
                OptimizationDecision.instance_id == inst_id
            ).order_by(OptimizationDecision.rank_order.asc()).all()
            
            print(f"\nAll Generated Decision Candidates ({len(all_decs)} candidate actions):")
            for d in all_decs:
                status_str = "ACTIVE & COMPLIANT" if d.is_active else ("POLICY COMPLIANT" if d.is_policy_compliant else "EXCLUDED")
                print(f"  - Rank {d.rank_order}: Action='{d.decision}' | Score={d.decision_score} | Savings=${d.estimated_monthly_savings}/mo | Status={status_str}")
                print(f"    Rationale: {d.rationale}")
                
            # 4. Active Primary Recommendation
            primary = next((d for d in all_decs if d.is_primary), None)
            if primary:
                print(f"\nFinal Primary Recommendation: '{primary.decision}'")
                print(f"  Decision Score: {primary.decision_score}")
                print(f"  Estimated Savings: ${primary.estimated_monthly_savings}/mo")
                
                # Policy Evaluation for Primary
                p_eval = db.query(PolicyEvaluation).filter(PolicyEvaluation.decision_id == primary.id).first()
                if p_eval:
                    print(f"  Policy Status: {p_eval.status}")
                    print(f"  Policy Reason: {p_eval.reason}")
                else:
                    print(f"  Policy Status: No policy evaluation row found.")
                    
                # Explainability summary
                try:
                    exp = ExplanationService.get_explanation(db, primary.id)
                    print(f"  Explainability Summary: {exp.summary_text if hasattr(exp, 'summary_text') else exp}")
                except Exception as e:
                    print(f"  Explainability error: {e}")

    finally:
        db.close()

if __name__ == "__main__":
    main()
