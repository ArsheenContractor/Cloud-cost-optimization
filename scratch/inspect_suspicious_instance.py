import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend")))

from app.database import SessionLocal
from app.models import CloudResource, TelemetryMetric, ProcessedMetric, OptimizationCandidate, OptimizationDecision, PolicyEvaluation

def main():
    db = SessionLocal()
    try:
        real_ids = ["i-0238a72b4d3008c6d", "i-07c687f4ec385abf4", "i-0c4be6217a0dfbb57"]
        
        for inst_id in real_ids:
            print("="*60)
            print(f"INSTANCE AUDIT: {inst_id}")
            print("="*60)
            
            res = db.query(CloudResource).filter(CloudResource.resource_id == inst_id).first()
            if not res:
                print("Not found in CloudResource table!")
                continue
                
            print(f"Resource State: {res.state} | Type: {res.resource_type} | Region: {res.region} | Metadata: {res.service_metadata}")
            
            # 1. Telemetry Metrics Summary
            metrics = db.query(TelemetryMetric).filter(TelemetryMetric.resource_id == inst_id).order_by(TelemetryMetric.timestamp.asc()).all()
            print(f"\n1. Telemetry Metrics Rows Count: {len(metrics)}")
            cpus = [m.metric_value for m in metrics if m.metric_name == "CPUUtilization"]
            net_in = [m.metric_value for m in metrics if m.metric_name == "NetworkIn"]
            net_out = [m.metric_value for m in metrics if m.metric_name == "NetworkOut"]
            
            if cpus:
                print(f"   CPU Count: {len(cpus)} | Avg: {sum(cpus)/len(cpus):.2f}% | Min: {min(cpus):.2f}% | Max: {max(cpus):.2f}%")
            if net_in:
                print(f"   NetIn Count: {len(net_in)} | Avg: {sum(net_in)/len(net_in):.2f} B/s")
            if net_out:
                print(f"   NetOut Count: {len(net_out)} | Avg: {sum(net_out)/len(net_out):.2f} B/s")
                
            # 2. Processed Metrics Summary
            pm_list = db.query(ProcessedMetric).filter(ProcessedMetric.instance_id == inst_id).order_by(ProcessedMetric.timestamp.asc()).all()
            print(f"\n2. Processed Metrics Rows Count: {len(pm_list)}")
            if pm_list:
                pm_cpus = [pm.cpu_utilization for pm in pm_list]
                pm_idles = [pm.is_idle for pm in pm_list]
                pm_cats = [pm.cpu_load_category for pm in pm_list]
                print(f"   Processed CPU Avg: {sum(pm_cpus)/len(pm_cpus):.2f}% | Min: {min(pm_cpus):.2f}% | Max: {max(pm_cpus):.2f}%")
                print(f"   Is Idle Count: {sum(1 for i in pm_idles if i)} / {len(pm_idles)}")
                print(f"   Categories: {set(pm_cats)}")
                
            # 3. Rule Engine Candidates
            candidates = db.query(OptimizationCandidate).filter(OptimizationCandidate.instance_id == inst_id).all()
            print(f"\n3. Optimization Candidates in DB: {len(candidates)}")
            for c in candidates:
                print(f"   [ID {c.id}] Rule: {c.rule_name} | Active: {c.is_active} | Severity: {c.severity} | Reason: {c.finding_reason}")
                
            # 4. Optimization Decisions
            decisions = db.query(OptimizationDecision).filter(OptimizationDecision.instance_id == inst_id).all()
            print(f"\n4. Optimization Decisions in DB: {len(decisions)}")
            for d in decisions:
                print(f"   [ID {d.id}] Decision: {d.decision} | Active: {d.is_active} | Score: {d.decision_score} | Savings: ${d.estimated_monthly_savings}/mo | Rationale: {d.rationale}")
                
            # 5. Policy Evaluations
            if decisions:
                d_ids = [d.id for d in decisions]
                p_evals = db.query(PolicyEvaluation).filter(PolicyEvaluation.decision_id.in_(d_ids)).all()
                print(f"\n5. Policy Evaluations in DB: {len(p_evals)}")
                for pe in p_evals:
                    print(f"   [Decision {pe.decision_id}] Policy Status: {pe.status} | Reason: {pe.reason}")

    finally:
        db.close()

if __name__ == "__main__":
    main()
