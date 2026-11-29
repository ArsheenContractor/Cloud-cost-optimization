import os
import sys
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend")))

from app.database import SessionLocal
from app.models import ProcessedMetric, CloudResource, OptimizationDecision

db = SessionLocal()
try:
    print("=== Resources ===")
    resources = db.query(CloudResource).all()
    for r in resources:
        print(f"ID={r.resource_id}, Type={r.resource_type}, State={r.state}")
        
    print("\n=== Active Decisions ===")
    decisions = db.query(OptimizationDecision).filter(OptimizationDecision.is_active == True).all()
    for d in decisions:
        print(f"ID={d.id}, InstanceId={d.instance_id}, Decision={d.decision}, Savings={d.estimated_monthly_savings}, Risk={d.risk_level}, Active={d.is_active}, Primary={d.is_primary}")
        
finally:
    db.close()
