from pydantic import BaseModel
from datetime import datetime
from typing import Optional

class EC2InstanceBase(BaseModel):
    instance_id: str
    instance_type: str
    state: str
    region: str
    launch_time: Optional[datetime] = None

class EC2InstanceCreate(EC2InstanceBase):
    pass

class EC2InstanceResponse(EC2InstanceBase):
    id: int
    created_at: datetime

    class Config:
        from_attributes = True

class TelemetryMetricBase(BaseModel):
    instance_id: str
    timestamp: datetime
    cpu_utilization: Optional[float] = None
    memory_utilization: Optional[float] = None
    network_in: Optional[float] = None
    network_out: Optional[float] = None

class TelemetryMetricCreate(TelemetryMetricBase):
    pass

class TelemetryMetricResponse(TelemetryMetricBase):
    id: int
    created_at: datetime

    class Config:
        from_attributes = True
