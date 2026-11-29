import os
import sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend")))

import boto3
from datetime import datetime, timezone, timedelta
from app.config import settings
from app.database import SessionLocal
from app.models import CloudResource, TelemetryMetric

def check_live_cw():
    session = boto3.Session(
        aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
        aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
        region_name=settings.AWS_DEFAULT_REGION
    )
    ec2 = session.client("ec2")
    cw = session.client("cloudwatch")
    
    resp = ec2.describe_instances()
    now = datetime.now(timezone.utc)
    start_time = now - timedelta(hours=2)
    
    print(f"Current UTC Time: {now}")
    print(f"Current Local IST Time: {datetime.now()}")
    
    for r in resp.get("Reservations", []):
        for inst in r.get("Instances", []):
            inst_id = inst["InstanceId"]
            state = inst["State"]["Name"]
            print(f"\nInstance {inst_id} (State: {state}):")
            
            res = cw.get_metric_statistics(
                Namespace="AWS/EC2",
                MetricName="CPUUtilization",
                Dimensions=[{"Name": "InstanceId", "Value": inst_id}],
                StartTime=start_time,
                EndTime=now,
                Period=300,
                Statistics=["Average"]
            )
            dps = res.get("Datapoints", [])
            print(f"  - CloudWatch returned {len(dps)} datapoints for CPUUtilization in last 2 hours.")
            if dps:
                dps_sorted = sorted(dps, key=lambda x: x["Timestamp"])
                print(f"  - Oldest DP Timestamp: {dps_sorted[0]['Timestamp']}")
                print(f"  - Newest DP Timestamp: {dps_sorted[-1]['Timestamp']}")

if __name__ == "__main__":
    check_live_cw()
