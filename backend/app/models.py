from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey
from sqlalchemy.sql import func
from app.database import Base

class EC2Instance(Base):
    __tablename__ = "ec2_instances"

    id = Column(Integer, primary_key=True, index=True)
    instance_id = Column(String, unique=True, index=True, nullable=False)
    instance_type = Column(String, nullable=False)
    state = Column(String, nullable=False)
    region = Column(String, nullable=False)
    launch_time = Column(DateTime, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

class TelemetryMetric(Base):
    __tablename__ = "telemetry_metrics"

    id = Column(Integer, primary_key=True, index=True)
    instance_id = Column(String, ForeignKey("ec2_instances.instance_id"), index=True, nullable=False)
    timestamp = Column(DateTime(timezone=True), index=True, nullable=False)
    cpu_utilization = Column(Float, nullable=True)
    memory_utilization = Column(Float, nullable=True)
    network_in = Column(Float, nullable=True)
    network_out = Column(Float, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
