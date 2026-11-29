import sys
import os
import random
from datetime import datetime, timedelta, timezone

sys.path.insert(0, r"d:\cloud pakka finall\cloud ui\cloud ui\cloud pakka final\cloust cost platform 1\major\backend")
os.chdir(r"d:\cloud pakka finall\cloud ui\cloud ui\cloud pakka final\cloust cost platform 1\major\backend")

from app.database import SessionLocal
from app.models import ProcessedMetric, CloudResource, OptimizationCandidate, OptimizationDecision, PolicyEvaluation
from app.rules.rule_evaluator import evaluate_business_rules
from app.decision.decision_engine import generate_remediation_decisions
from app.policy.policy_engine import validate_decisions_against_policies

db = SessionLocal()

print("--- Updating cloud-demo-lambda-2 telemetry to 5000 invocations ---")
pms = db.query(ProcessedMetric).filter(
    ProcessedMetric.instance_id == "cloud-demo-lambda-2"
).order_by(ProcessedMetric.timestamp.asc()).all()

# Generate 24 integers summing to exactly 5000
target_total = 5000
weights = [random.uniform(0.85, 1.15) for _ in range(len(pms))]
total_weight = sum(weights)
scaled = [int(w / total_weight * target_total) for w in weights]
diff = target_total - sum(scaled)
scaled[0] += diff

print(f"Generated {len(scaled)} intervals summing to {sum(scaled)}")

for i, pm in enumerate(pms):
    inv = float(scaled[i])
    pm.cpu_utilization = inv
    pm.cpu_normalized = round(inv / 1000.0, 4)
    pm.rolling_average_cpu = inv
    pm.network_total_mb = 180.0  # 180 ms avg execution duration
    pm.cpu_load_category = "Moderate"

# Also update service_metadata on CloudResource
res_lambda = db.query(CloudResource).filter(CloudResource.resource_id == "cloud-demo-lambda-2").first()
if res_lambda:
    sm = res_lambda.service_metadata or {}
    sm["invocations_24h"] = target_total
    sm["avg_duration_ms"] = 180.0
    res_lambda.service_metadata = sm

db.commit()

print(f"Verified PM sum for cloud-demo-lambda-2: {sum(pm.cpu_utilization for pm in pms)}")

print("\n--- Running Rule Evaluator ---")
rules_res = evaluate_business_rules(db)
print("Rules evaluated result:", rules_res)

candidates = db.query(OptimizationCandidate).filter(OptimizationCandidate.is_active == True).all()
print(f"Total active candidates: {len(candidates)}")
for c in candidates:
    sev = (c.metrics_summary or {}).get("rule_severity", "N/A")
    print(f"  Candidate: {c.instance_id} | Rule: {c.rule_name} | Severity: {sev}")

print("\n--- Running Decision Engine ---")
dec_res = generate_remediation_decisions(db)
print("Decisions generated result:", dec_res)

decisions = db.query(OptimizationDecision).filter(OptimizationDecision.is_primary == True).all()
print(f"Total primary decisions: {len(decisions)}")
for d in decisions:
    print(f"  Decision: {d.instance_id} | Action: {d.decision} | Est Savings: ${d.estimated_monthly_savings}/mo | Score: {d.decision_score}")

print("\n--- Running Policy Engine ---")
pol_res = validate_decisions_against_policies(db)
print("Policy result:", pol_res)

policies = db.query(PolicyEvaluation).all()
print(f"Total policy evaluations: {len(policies)}")
for p in policies:
    print(f"  Policy: {p.instance_id} | Status: {p.status} | Operator Status: {p.operator_status}")

db.close()
print("Pipeline run complete!")
