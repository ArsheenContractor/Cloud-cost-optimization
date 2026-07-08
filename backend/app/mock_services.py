import random
from datetime import datetime, timedelta, timezone
from typing import List, Dict, Any

def get_mock_instances() -> List[Dict[str, Any]]:
    """
    Returns a list of mock EC2 instances representing AWS assets.
    """
    instance_types = ["t3.medium", "m5.large", "c6g.xlarge", "r5.2xlarge", "t3.micro"]
    states = ["running", "running", "running", "stopped", "running"]
    regions = ["us-east-1", "us-east-1", "us-west-2", "eu-west-1", "ap-south-1"]
    
    mock_list = []
    # Generate 5 stable mock instances
    for i in range(5):
        inst_id = f"i-0a{i}b{9-i}c{i+2}d{8-i}e"
        launch_dt = datetime.now(timezone.utc) - timedelta(days=random.randint(5, 120))
        mock_list.append({
            "id": i + 1,
            "instance_id": inst_id,
            "instance_type": instance_types[i],
            "state": states[i],
            "region": regions[i],
            "launch_time": launch_dt,
            "created_at": datetime.now(timezone.utc)
        })
    return mock_list

def get_mock_metrics(instance_id: str, hours: int = 24) -> List[Dict[str, Any]]:
    """
    Generates a series of mock CPU, memory, and network metrics for a given instance ID.
    Uses sin-curves + random offsets to look like real telemetry.
    """
    metrics = []
    base_time = datetime.now(timezone.utc)
    
    # Deterministic base seed from instance_id string to make metrics consistent
    seed_offset = sum(ord(c) for c in instance_id) % 100
    
    for h in range(hours, 0, -1):
        timestamp = base_time - timedelta(hours=h)
        
        # CPU sine wave logic (fluctuates between 15% and 75% depending on time of day)
        hour_factor = (timestamp.hour + seed_offset) % 24
        cpu = 35.0 + 20.0 * (hour_factor / 12.0 - 1.0) + random.uniform(-8.0, 8.0)
        cpu = max(1.0, min(99.0, cpu))
        
        # Memory stays relatively flat (e.g. around 65%)
        mem = 62.5 + random.uniform(-2.0, 2.0)
        
        # Network stats
        net_in = 1500.0 + 800.0 * (hour_factor / 12.0 - 1.0) + random.uniform(-200.0, 200.0)
        net_out = 1200.0 + 600.0 * (hour_factor / 12.0 - 1.0) + random.uniform(-150.0, 150.0)
        
        metrics.append({
            "id": h,
            "instance_id": instance_id,
            "timestamp": timestamp,
            "cpu_utilization": round(cpu, 2),
            "memory_utilization": round(mem, 2),
            "network_in": round(max(0.0, net_in), 2),
            "network_out": round(max(0.0, net_out), 2),
            "created_at": base_time
        })
        
    return metrics
