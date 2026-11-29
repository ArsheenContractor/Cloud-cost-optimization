import sys
import os
from datetime import datetime, timezone

# Add backend directory to sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend")))

from app.database import SessionLocal
from app.models import CloudResource, TelemetryMetric, ProcessedMetric, OptimizationDecision, PolicyEvaluation, AutomationAuditLog
from app.collector.aws_collector import sync_aws_data
from app.rules.rule_evaluator import evaluate_business_rules
from app.decision.decision_engine import generate_remediation_decisions
from app.policy.policy_engine import validate_decisions_against_policies
from app.services.explanation_service import ExplanationService

def run_audit():
    db = SessionLocal()
    try:
        print("=========================================================")
        print("        REAL AWS END-TO-END VALIDATION AUDIT             ")
        print("=========================================================")
        
        resources = db.query(CloudResource).all()
        print(f"\nTotal Cloud Resources in DB: {len(resources)}")
        for r in resources:
            print(f" - ID: {r.resource_id} | Type: {r.resource_type} | State: {r.state} | Region: {r.region} | Metadata: {r.service_metadata}")

        print("\n---------------------------------------------------------")
        print("1. TELEMETRY METRICS AUDIT")
        print("---------------------------------------------------------")
        for r in resources:
            metrics = db.query(TelemetryMetric).filter(TelemetryMetric.resource_id == r.resource_id).order_by(TelemetryMetric.timestamp.asc()).all()
            print(f"\nResource: {r.resource_id} (Total rows: {len(metrics)})")
            
            # Check unique metric names
            m_names = set(m.metric_name for m in metrics)
            print(f"  Metric names present: {m_names}")
            
            # Group by metric_name
            for mname in m_names:
                sub = [m for m in metrics if m.metric_name == mname]
                timestamps = [m.timestamp for m in sub]
                vals = [m.metric_value for m in sub if m.metric_value is not None]
                dupes = len(timestamps) - len(set(timestamps))
                avg_val = sum(vals) / len(vals) if vals else 0.0
                min_val = min(vals) if vals else 0.0
                max_val = max(vals) if vals else 0.0
                print(f"  [{mname}] count: {len(sub)}, dupes: {dupes}, avg: {avg_val:.2f}, min: {min_val:.2f}, max: {max_val:.2f}")
                if sub:
                    print(f"     First 3 datapoints: {[(m.timestamp.strftime('%H:%M'), m.metric_value) for m in sub[:3]]}")
                    print(f"     Last 3 datapoints:  {[(m.timestamp.strftime('%H:%M'), m.metric_value) for m in sub[-3:]]}")

        print("\n---------------------------------------------------------")
        print("2. PROCESSED METRICS AUDIT")
        print("---------------------------------------------------------")
        for r in resources:
            p_metrics = db.query(ProcessedMetric).filter(ProcessedMetric.instance_id == r.resource_id).order_by(ProcessedMetric.timestamp.asc()).all()
            print(f"\nResource: {r.resource_id} (Processed rows: {len(p_metrics)})")
            if p_metrics:
                cpus = [pm.cpu_utilization for pm in p_metrics]
                nets = [pm.network_total_mb for pm in p_metrics]
                idles = [pm.is_idle for pm in p_metrics]
                mean_cpu = sum(cpus) / len(cpus)
                sorted_cpu = sorted(cpus)
                p90_idx = int(len(sorted_cpu) * 0.90)
                p95_idx = int(len(sorted_cpu) * 0.95)
                p90_cpu = sorted_cpu[min(p90_idx, len(sorted_cpu)-1)]
                p95_cpu = sorted_cpu[min(p95_idx, len(sorted_cpu)-1)]
                
                print(f"  Mean CPU: {mean_cpu:.2f}% | Max CPU: {max(cpus):.2f}% | P90: {p90_cpu:.2f}% | P95: {p95_cpu:.2f}%")
                print(f"  Net Total MB Avg: {sum(nets)/len(nets):.4f} MB | Max Net: {max(nets):.4f} MB")
                print(f"  Idle Flags Count: {sum(1 for i in idles if i)} / {len(idles)}")
                print(f"  Categories: Low: {sum(1 for pm in p_metrics if pm.cpu_load_category=='Low')}, Mod: {sum(1 for pm in p_metrics if pm.cpu_load_category=='Moderate')}, High: {sum(1 for pm in p_metrics if pm.cpu_load_category=='High')}")

        print("\n---------------------------------------------------------")
        print("3. RULE ENGINE EVALUATION")
        print("---------------------------------------------------------")
        eval_res = evaluate_business_rules(db)
        print(f"Rule Engine output: {eval_res}")

        print("\n---------------------------------------------------------")
        from app.analytics.data_processor import predict_idle_probability
        for r in resources:
            p_metrics = db.query(ProcessedMetric).filter(ProcessedMetric.instance_id == r.resource_id).all()
            prob = predict_idle_probability(p_metrics)
            print(f"  Resource: {r.resource_id} | Idle Probability: {prob}%")
            pass

        print("\n---------------------------------------------------------")
        print("5. DECISION ENGINE EVALUATION")
        print("---------------------------------------------------------")
        dec_res = generate_remediation_decisions(db)
        print(f"Decision Engine output: {dec_res}")
        decisions = db.query(OptimizationDecision).all()
        for d in decisions:
            print(f" - Resource: {d.instance_id} | Action: {d.decision} | Score: {d.decision_score} | Savings: ${d.estimated_monthly_savings}/mo | Rationale: {d.rationale}")

        print("\n---------------------------------------------------------")
        print("6. POLICY ENGINE EVALUATION")
        print("---------------------------------------------------------")
        pol_res = validate_decisions_against_policies(db)
        print(f"Policy Engine output: {pol_res}")
        policies = db.query(PolicyEvaluation).all()
        for pe in policies:
            print(f" - Decision ID: {pe.decision_id} | Status: {pe.status} | Reason: {pe.reason}")

    finally:
        db.close()

if __name__ == "__main__":
    run_audit()
