import os
import sys
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend")))

from app.database import SessionLocal
from app.routes.processed_metrics import get_resource_preprocessing_activity

db = SessionLocal()
try:
    resources_to_test = [
        "i-0c4be6217a0dfbb57",
        "i-0238a72b4d3008c6d",
        "s3-demo-bucket-major",
        "s3-bucket2-majordemo",
        "cloud-cost-lambda"
    ]
    
    for r_id in resources_to_test:
        print(f"=== Testing Activity for Resource: {r_id} ===")
        try:
            res = get_resource_preprocessing_activity(r_id, hours=24, db=db)
            print("Response:", res)
        except Exception as e:
            print("Error:", e)
        print()
finally:
    db.close()
