import sys
import os

sys.path.insert(0, r"d:\cloud pakka finall\cloud ui\cloud ui\cloud pakka final\cloust cost platform 1\major\backend")
os.chdir(r"d:\cloud pakka finall\cloud ui\cloud ui\cloud pakka final\cloust cost platform 1\major\backend")

from app.database import SessionLocal
from app.collector.aws_collector import LambdaCollector
from app.preprocessing.data_processor import preprocess_raw_telemetry
from app.rules.rule_evaluator import evaluate_business_rules
from app.decision.decision_engine import generate_remediation_decisions
from app.policy.policy_engine import validate_decisions_against_policies
from app.decision.scoring_engine import calculate_baseline_cost
from app.models import CloudResource, ProcessedMetric, OptimizationCandidate, OptimizationDecision

db = SessionLocal()

print("=== 1. SYNCING LIVE AWS LAMBDA DATA ===")
collector = LambdaCollector(db, is_mock=False)
sync_res = collector.sync()
print("Live Lambda sync completed:", sync_res)

print("\n=== 2. PREPROCESSING RAW TELEMETRY ===")
prep_res = preprocess_raw_telemetry(db, hours=24)
print("Preprocessing completed:", prep_res)

print("\n=== 3. VERIFYING INGESTED DATA IN DB ===")
for fname in ["cloud-demo-lambda-2", "cloud-cost-lambda"]:
    res = db.query(CloudResource).filter(CloudResource.resource_id == fname).first()
    pms = db.query(ProcessedMetric).filter(ProcessedMetric.instance_id == fname).all()
    inv_sum = sum(pm.cpu_utilization for pm in pms if pm.cpu_utilization is not None)
    base_cost = calculate_baseline_cost(res, None, db)
    print(f"Resource: {fname}")
    print(f"  Service metadata: {res.service_metadata}")
    print(f"  ProcessedMetric count: {len(pms)} | Invocations sum: {inv_sum}")
    print(f"  Baseline monthly cost: USD {base_cost:.4f}")

print("\n=== 4. EVALUATING RULES ===")
rules_res = evaluate_business_rules(db)
print("Rules evaluated:", rules_res)
cands = db.query(OptimizationCandidate).filter(
    OptimizationCandidate.instance_id.in_(["cloud-demo-lambda-2", "cloud-cost-lambda"]),
    OptimizationCandidate.is_active == True
).all()
for c in cands:
    print(f"  Candidate {c.instance_id}: Rule={c.rule_name} | Finding={c.finding_reason}")

print("\n=== 5. GENERATING DECISIONS ===")
dec_res = generate_remediation_decisions(db)
print("Decisions generated:", dec_res)
for fname in ["cloud-demo-lambda-2", "cloud-cost-lambda"]:
    d = db.query(OptimizationDecision).filter(
        OptimizationDecision.instance_id == fname,
        OptimizationDecision.is_primary == True
    ).order_by(OptimizationDecision.id.desc()).first()
    if d:
        print(f"  Decision for {fname}: Action={d.decision} | Est Savings=USD {d.estimated_monthly_savings:.4f} | Score={d.decision_score} | Stage={d.execution_stage}")

print("\n=== 6. VALIDATING POLICIES ===")
pol_res = validate_decisions_against_policies(db)
print("Policy validation:", pol_res)

for fname in ["cloud-demo-lambda-2", "cloud-cost-lambda"]:
    d = db.query(OptimizationDecision).filter(
        OptimizationDecision.instance_id == fname,
        OptimizationDecision.is_primary == True
    ).order_by(OptimizationDecision.id.desc()).first()
    if d:
        print(f"  Final Decision for {fname}: Action={d.decision} | Stage={d.execution_stage} | Due={d.execution_due_at}")

db.close()
print("All done!")
