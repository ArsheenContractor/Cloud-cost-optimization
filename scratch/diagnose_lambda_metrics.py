import os
import sys
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend")))

from app.database import SessionLocal
from app.routes.metrics import read_all_metrics

db = SessionLocal()
try:
    res = read_all_metrics(summary=True, hours=24, db=db)
    print("Keys:", list(res.keys()))
    print("ec2 len:", len(res.get("ec2", [])))
    print("s3 len:", len(res.get("s3", [])))
    print("lambda len:", len(res.get("lambda", [])))
    print("lambda values:", res.get("lambda", []))
finally:
    db.close()
