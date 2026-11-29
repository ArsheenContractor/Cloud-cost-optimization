import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend")))

from app.database import SessionLocal
from app.models import CloudResource, ProcessedMetric, TelemetryMetric, OptimizationCandidate, OptimizationDecision
from app.collector.aws_collector import EC2Collector
from app.preprocessing.data_processor import preprocess_raw_telemetry
from app.rules.rule_evaluator import evaluate_business_rules
from app.decision.scoring_engine import generate_and_score_all_actions

def main():
    db = SessionLocal()
    try:
        real_ids = ["i-0c4be6217a0dfbb57", "i-0238a72b4d3008c6d", "i-07c687f4ec385abf4"]
        
        # Clean existing telemetry to test genuine live ingestion
        for rid in real_ids:
            db.query(ProcessedMetric).filter(ProcessedMetric.instance_id == rid).delete()
            db.query(TelemetryMetric).filter(TelemetryMetric.resource_id == rid).delete()
        db.commit()
        
        print("1. Ingesting Genuine Live CloudWatch Observations...")
        collector = EC2Collector(db, is_mock=False)
        collector.sync()
        
        print("2. Preprocessing Telemetry...")
        preprocess_raw_telemetry(db)
        
        print("3. Evaluating Business Rules...")
        evaluate_business_rules(db)
        
        print("\n" + "="*70)
        print("PROVISIONAL EVIDENCE COVERAGE OUTPUT FOR REAL AWS INSTANCES")
        print("="*70)
        
        for res_id in real_ids:
            res = db.query(CloudResource).filter(CloudResource.resource_id == res_id).first()
            cand = db.query(OptimizationCandidate).filter(
                OptimizationCandidate.instance_id == res_id,
                OptimizationCandidate.is_active == True
            ).first()
            
            p_metrics = db.query(ProcessedMetric).filter(ProcessedMetric.instance_id == res_id).all()
            
            print(f"\nResource ID: {res_id}")
            print(f"  AWS Launch Time (UTC): {res.launch_time}")
            print(f"  Genuine Datapoints Stored: {len(p_metrics)}")
            print(f"  Candidate Rule Fired: '{cand.rule_name if cand else 'None'}'")
            print(f"  Severity: '{cand.severity if cand else 'None'}'")
            print(f"  Finding Reason: '{cand.finding_reason if cand else 'None'}'")
            
            decs = generate_and_score_all_actions(db, res)
            for dec in decs:
                if dec.is_primary:
                    s_details = dec.scoring_details or {}
                    factors = s_details.get("factors", {})
                    print(f"  Active Primary Decision: '{dec.decision}' | Score={dec.decision_score} | Savings=${dec.estimated_monthly_savings}/mo")
                    print(f"    Factors: Cost Savings={factors.get('cost_savings')}, Safety={factors.get('performance_safety')}, Feasibility={factors.get('operational_feasibility')}, Confidence={factors.get('decision_confidence')}")
                    print(f"    Confidence Breakdown: C_ML={factors.get('C_ML')}, C_telemetry={factors.get('C_telemetry')}, C_agreement={factors.get('C_agreement')}")
                    print(f"    Rationale: {dec.rationale}")

    finally:
        db.close()

if __name__ == "__main__":
    main()
