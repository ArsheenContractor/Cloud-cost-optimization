import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend")))

from app.database import SessionLocal
from app.models import CloudResource, OptimizationCandidate, ProcessedMetric
from app.assessment import AssessmentEngine
from app.analytics.data_processor import predict_idle_probability

def main():
    db = SessionLocal()
    try:
        real_ids = ["i-0c4be6217a0dfbb57", "i-0238a72b4d3008c6d", "i-07c687f4ec385abf4"]
        
        print("="*60)
        print("REAL PRODUCTION EC2 INSTANCE ASSESSMENTS")
        print("="*60)
        
        for inst_id in real_ids:
            res = db.query(CloudResource).filter(CloudResource.resource_id == inst_id).first()
            if not res:
                continue
            cand = db.query(OptimizationCandidate).filter(
                OptimizationCandidate.instance_id == inst_id,
                OptimizationCandidate.is_active == True
            ).first()
            
            assessment = AssessmentEngine.assess_resource(db, res, cand)
            
            p_metrics = db.query(ProcessedMetric).filter(ProcessedMetric.instance_id == inst_id).all()
            idle_prob = predict_idle_probability(p_metrics)
            
            print(f"\nResource ID: {inst_id}")
            print(f"  State: {res.state} | Type: {res.service_metadata.get('instance_type')} | Region: {res.region}")
            print(f"  Candidate Rule: '{cand.rule_name if cand else 'None'}'")
            print(f"  utilization_profile: '{assessment.utilization_profile}'")
            print(f"  optimization_potential_score: {assessment.optimization_potential_score}")
            print(f"  performance_risk_score: {assessment.performance_risk_score}")
            print(f"  confidence: {assessment.confidence}")
            print(f"  idle_probability: {idle_prob}%")

    finally:
        db.close()

if __name__ == "__main__":
    main()
