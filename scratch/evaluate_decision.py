import os
import sys
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend")))

from app.database import SessionLocal
from app.decision import generate_remediation_decisions

db = SessionLocal()
try:
    print("Running generate_remediation_decisions...")
    res = generate_remediation_decisions(db)
    print("Result:", res)
finally:
    db.close()
