import os
import sys

# Ensure parent directory is in python path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend")))

from app.database import SessionLocal
from app.collector.aws_collector import sync_aws_data
from app.preprocessing.data_processor import preprocess_raw_telemetry
from app.rules.rule_evaluator import evaluate_business_rules
from app.decision.decision_engine import generate_remediation_decisions
from app.policy.policy_engine import validate_decisions_against_policies
from app.automation.automation_engine import calculate_roi_aggregates

db = SessionLocal()
try:
    print("--- 1. Syncing AWS Data (Collectors) ---")
    sync_res = sync_aws_data(db)
    print("Sync Result:", sync_res)

    print("\n--- 2. Telemetry Metric Preprocessing ---")
    prep_res = preprocess_raw_telemetry(db)
    print("Preprocessing Result:", prep_res)

    print("\n--- 3. Rule Engine Evaluation ---")
    rule_res = evaluate_business_rules(db)
    print("Rule Engine Result:", rule_res)

    print("\n--- 4. Remediation Decisions Generation ---")
    dec_res = generate_remediation_decisions(db)
    print("Remediation Decisions Result:", dec_res)

    print("\n--- 5. Policy Engine Validation ---")
    policy_res = validate_decisions_against_policies(db)
    print("Policy Engine Result:", policy_res)

    print("\n--- 6. ROI Aggregates Calculation ---")
    roi_res = calculate_roi_aggregates(db)
    print("ROI Aggregates Result:", roi_res)

finally:
    db.close()
