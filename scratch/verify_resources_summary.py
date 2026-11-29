import os
import sys
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend")))

from app.database import SessionLocal
from app.models import TelemetryMetric, CloudResource

db = SessionLocal()
try:
    resources = [
        "i-0c4be6217a0dfbb57",
        "s3-demo-bucket-major",
        "cloud-cost-lambda"
    ]
    
    for r_id in resources:
        res = db.query(CloudResource).filter(CloudResource.resource_id == r_id).first()
        print(f"=== Resource {r_id} ({res.resource_type}) ===")
        metrics = db.query(TelemetryMetric).filter(TelemetryMetric.resource_id == r_id).order_by(TelemetryMetric.timestamp.asc()).all()
        
        # CPU
        if res.resource_type == "ec2":
            cpu_vals = [m.metric_value for m in metrics if m.metric_name == "CPUUtilization"]
            if cpu_vals:
                avg_cpu = sum(cpu_vals) / len(cpu_vals)
                print(f"CPU Utilization: Avg = {avg_cpu:.2f}%")
            
            net_in_out = [m.metric_value for m in metrics if m.metric_name in ["NetworkIn", "NetworkOut"]]
            # To match frontend:
            # m => m.network_in ? (m.network_in + (m.network_out || 0)) / (1024.0 * 1024.0) : 0
            # Wait, let's group by timestamp for NetworkIn/NetworkOut
            from collections import defaultdict
            grouped = defaultdict(dict)
            for m in metrics:
                if m.metric_name in ["NetworkIn", "NetworkOut"]:
                    grouped[m.timestamp][m.metric_name] = m.metric_value
            net_vals = []
            for ts, vals in grouped.items():
                net_in = vals.get("NetworkIn")
                net_out = vals.get("NetworkOut", 0)
                if net_in is not None:
                    net_vals.append((net_in + net_out) / (1024.0 * 1024.0))
            if net_vals:
                total_net = sum(net_vals)
                print(f"Network Activity: Total = {total_net:.2f} MB")
                
        elif res.resource_type == "s3":
            size_vals = [m.metric_value / (1024.0 * 1024.0) for m in metrics if m.metric_name == "BucketSizeBytes"]
            if size_vals:
                latest_size = size_vals[-1]
                print(f"Bucket Size: Latest = {latest_size:.2f} MB")
                
            obj_vals = [m.metric_value for m in metrics if m.metric_name == "NumberOfObjects"]
            if obj_vals:
                latest_obj = obj_vals[-1]
                print(f"Objects Count: Latest = {latest_obj}")
                
        elif res.resource_type == "lambda":
            inv_vals = [m.metric_value for m in metrics if m.metric_name == "Invocations"]
            if inv_vals:
                total_inv = sum(inv_vals)
                print(f"Lambda Invocations: Total = {total_inv}")
                
            dur_vals = [m.metric_value for m in metrics if m.metric_name == "Duration"]
            if dur_vals:
                avg_dur = sum(dur_vals) / len(dur_vals)
                print(f"Lambda Duration: Avg = {avg_dur:.2f} ms")
        print()
finally:
    db.close()
