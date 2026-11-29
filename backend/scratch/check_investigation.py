import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datetime import datetime, timedelta, timezone
from app.database import SessionLocal
from app.models import CloudResource, ProcessedMetric, TelemetryMetric, OptimizationCandidate, OptimizationDecision, PolicyEvaluation

db = SessionLocal()
now_utc = datetime.now(timezone.utc)
time_window = now_utc - timedelta(hours=24)

print("========================================")
print("1. S3 BUCKETS CHECK")
print("========================================")
s3_list = db.query(CloudResource).filter(CloudResource.resource_type == "s3").all()
for s in s3_list:
    pms = db.query(ProcessedMetric).filter(ProcessedMetric.instance_id == s.resource_id, ProcessedMetric.timestamp >= time_window).all()
    cands = db.query(OptimizationCandidate).filter(OptimizationCandidate.instance_id == s.resource_id, OptimizationCandidate.is_active == True).all()
    decs = db.query(OptimizationDecision).filter(OptimizationDecision.instance_id == s.resource_id, OptimizationDecision.is_active == True).all()
    latest_size_mb = pms[-1].network_total_mb if pms else 0.0
    avg_objects = (sum(m.cpu_utilization for m in pms) / len(pms)) if pms else 0.0
    print(f"Bucket: {s.resource_id} | State: {s.state} | Metadata: {s.service_metadata}")
    print(f"   24h Metrics Count: {len(pms)} | Size MB: {latest_size_mb:.4f} | Avg Objects: {avg_objects}")
    print(f"   Active Candidate: {[c.rule_name for c in cands]}")
    for d in decs:
        print(f"   Decision: {d.decision} | savings: +${d.estimated_monthly_savings}/mo | score: {d.decision_score} | rationale: {d.rationale}")

print("\n========================================")
print("2. CLOUD-DEMO-LAMBDA-2 INVOCATIONS")
print("========================================")
l2 = db.query(CloudResource).filter(CloudResource.resource_id == "cloud-demo-lambda-2").first()
if l2:
    pms = db.query(ProcessedMetric).filter(ProcessedMetric.instance_id == l2.resource_id, ProcessedMetric.timestamp >= time_window).all()
    tms_inv = db.query(TelemetryMetric).filter(TelemetryMetric.resource_id == l2.resource_id, TelemetryMetric.metric_name == "Invocations", TelemetryMetric.timestamp >= time_window).all()
    cand = db.query(OptimizationCandidate).filter(OptimizationCandidate.instance_id == l2.resource_id, OptimizationCandidate.is_active == True).first()
    print(f"Total Invocations in ProcessedMetric: {sum(m.cpu_utilization for m in pms)}")
    print(f"Total Invocations in TelemetryMetric: {sum(t.metric_value for t in tms_inv)}")
    print(f"Rule Finding in OptimizationCandidate: {cand.finding_reason if cand else 'None'}")

print("\n========================================")
print("3. DECISION ENGINE STATUS FOR KEEP RUNNING / KEEP CURRENT")
print("========================================")
keep_decs = db.query(OptimizationDecision).filter(
    OptimizationDecision.is_active == True,
    OptimizationDecision.decision.in_(["Recommend Keep Running", "Recommend Keep Standard", "Recommend Keep Current"])
).all()
for kd in keep_decs:
    evals = db.query(PolicyEvaluation).filter(PolicyEvaluation.decision_id == kd.id).all()
    print(f"Resource: {kd.instance_id} | Decision: {kd.decision} | Compliant: {kd.is_policy_compliant}")
    for ev in evals:
        print(f"   Eval status: {ev.status} | operator_status: {ev.operator_status} | reason: {ev.reason}")

print("\n========================================")
print("4. COST COMPARISON: AWS RESOURCES VS AI ANALYTICS")
print("========================================")
from app.routes.resources import get_resources
# check what resources endpoint returns for cloud-demo-lambda-2
all_res_data = get_resources(db=db)
for item in all_res_data:
    if "lambda" in item["resource_id"]:
        print(f"Resources Page -> ID: {item['resource_id']} | Estimated Monthly Cost: ${item.get('estimated_monthly_cost', 0):.2f}")

from app.routes.analytics import get_predictions
pred_data = get_predictions(include_summary=True, db=db)
for p in pred_data.get("predictions", []):
    if "lambda" in p["instance_id"]:
        print(f"Analytics Page -> ID: {p['instance_id']} | Baseline Cost: ${p.get('baseline_cost', 0):.2f}")

print("\n========================================")
print("5. ANOMALY DETECTION CHECK")
print("========================================")
from app.routes.analytics import get_system_analytics
sys_anom = get_system_analytics(db=db)
anoms = sys_anom.get("anomalies_detected", [])
print(f"Anomalies Count: {len(anoms)}")
for a in anoms[:5]:
    print(f"   Resource: {a.get('instance_id')} | Anomaly: {a.get('anomaly_type')} | Description: {a.get('description')} | Metric: {a.get('metric_name')}")

print("\n========================================")
print("6. RULE ENGINE S3 CANDIDATES CHECK")
print("========================================")
all_s3_cands = db.query(OptimizationCandidate).filter(OptimizationCandidate.is_active == True).all()
for c in all_s3_cands:
    print(f"Active Candidate ID: {c.instance_id} | Rule: {c.rule_name} | Reason: {c.finding_reason}")
db.close()
