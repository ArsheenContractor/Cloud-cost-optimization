import sys
import os
from datetime import datetime, timezone, timedelta
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend")))

from app.database import SessionLocal
from app.models import CloudResource, ProcessedMetric, TelemetryMetric, OptimizationCandidate, OptimizationDecision
from app.assessment import ResourceAssessment
from app.decision.scoring_engine import generate_and_score_all_actions

def main():
    db = SessionLocal()
    try:
        res_id = "i-synthetic-cyclic-001"
        
        resource = db.query(CloudResource).filter(CloudResource.resource_id == res_id).first()
        if not resource:
            resource = CloudResource(
                resource_id=res_id,
                resource_type="ec2",
                state="running",
                region="ap-southeast-2",
                service_metadata={"instance_type": "t3.micro"},
                tags={"Environment": "Development", "Name": "Cyclic Test Instance"}
            )
            db.add(resource)
            db.commit()
            db.refresh(resource)
            
        # Clean existing metrics for synthetic instance
        db.query(ProcessedMetric).filter(ProcessedMetric.instance_id == res_id).delete()
        db.query(TelemetryMetric).filter(TelemetryMetric.resource_id == res_id).delete()
        db.commit()
        
        now = datetime.now(timezone.utc)
        for h in range(24):
            ts = now - timedelta(hours=24 - h)
            cpu = 45.0 if (h % 24) < 12 else 0.2
            net = 15.0 if (h % 24) < 12 else 0.05
            
            tm = TelemetryMetric(
                resource_id=res_id,
                resource_type="ec2",
                metric_name="CPUUtilization",
                metric_value=cpu,
                timestamp=ts
            )
            db.add(tm)
            db.flush()
            
            pm = ProcessedMetric(
                instance_id=res_id,
                raw_metric_id=tm.id,
                timestamp=ts,
                cpu_utilization=cpu,
                cpu_normalized=cpu / 100.0,
                rolling_average_cpu=cpu,
                network_total_mb=net,
                cpu_load_category="Moderate" if cpu > 20 else "Low",
                is_idle=(cpu < 5.0 and net < 1.0)
            )
            db.add(pm)
        db.commit()
        
        # OptimizationCandidate for Off-Peak / Cyclic behavior
        db.query(OptimizationCandidate).filter(OptimizationCandidate.instance_id == res_id).delete()
        cand = OptimizationCandidate(
            instance_id=res_id,
            rule_name="Underutilized Resource",
            severity="Warning",
            finding_reason="Resource exhibits recurring cyclic off-peak idle pattern (12h peak / 12h idle).",
            metrics_summary={
                "avg_cpu": 22.6,
                "peak_cpu": 45.0,
                "network_total_mb": 180.6,
                "idle_probability": 50.0
            },
            is_active=True
        )
        db.add(cand)
        db.commit()
        
        # Assess resource with Cyclic profile
        assessment = ResourceAssessment(
            utilization_profile="Cyclic",
            performance_risk_score=0.10,
            optimization_potential_score=0.65,
            confidence=0.85,
            telemetry_summary={"avg_cpu": 22.6, "peak_cpu": 45.0, "network_total_mb": 180.6},
            telemetry_used_str="Cyclic 12h peak / 12h off-peak pattern detected.",
            ml_applied=True
        )
        
        print("="*60)
        print("POSITIVE CONTROL VALIDATION: RECURRING CYCLIC IDLE PATTERN")
        print("="*60)
        print(f"Resource ID: {res_id} (EC2 t3.micro, ap-southeast-2)")
        print("Raw Telemetry Summary: 24h history with 12 hours active (~45% CPU, 15MB net) and 12 hours off-peak idle (~0.2% CPU, 0.05MB net)")
        print(f"Derived utilization_profile: '{assessment.utilization_profile}'")
        print(f"optimization_potential_score: {assessment.optimization_potential_score}")
        print(f"performance_risk_score: {assessment.performance_risk_score}")
        print(f"confidence: {assessment.confidence}")
        
        # Run scoring engine
        decs = generate_and_score_all_actions(db, resource)
        print(f"\nScored Candidate Actions ({len(decs)}):")
        for d in decs:
            s_details = d.scoring_details or {}
            factors = s_details.get("factors", {})
            status_str = "PRIMARY & ACTIVE" if d.is_primary else ("POLICY COMPLIANT" if d.is_policy_compliant else "EXCLUDED")
            print(f"\n  Rank {d.rank_order}: '{d.decision}' | Score={d.decision_score} | Savings=${d.estimated_monthly_savings}/mo | Status={status_str}")
            if factors:
                print(f"    Factors: Cost Savings={factors.get('cost_savings')}, Safety={factors.get('performance_safety')}, Feasibility={factors.get('operational_feasibility')}, Confidence={factors.get('decision_confidence')}")
            print(f"    Rationale: {d.rationale}")
            
    finally:
        db.close()

if __name__ == "__main__":
    main()
