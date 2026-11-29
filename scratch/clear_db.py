from app.database import SessionLocal
from app.models import ProcessedMetric, TelemetryMetric, OptimizationCandidate, OptimizationDecision, PolicyEvaluation, EC2Instance

db = SessionLocal()
try:
    print("Clearing tables in correct order...")
    pe_deleted = db.query(PolicyEvaluation).delete()
    od_deleted = db.query(OptimizationDecision).delete()
    oc_deleted = db.query(OptimizationCandidate).delete()
    pm_deleted = db.query(ProcessedMetric).delete()
    tm_deleted = db.query(TelemetryMetric).delete()
    ec2_deleted = db.query(EC2Instance).delete()
    db.commit()
    print(f"Successfully cleared:\n- {pe_deleted} Policy Evaluations\n- {od_deleted} Decisions\n- {oc_deleted} Candidates\n- {pm_deleted} Processed Metrics\n- {tm_deleted} Telemetry Metrics\n- {ec2_deleted} EC2 Instances")
finally:
    db.close()
