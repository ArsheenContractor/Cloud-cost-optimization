import pytest
from unittest.mock import patch, MagicMock
from datetime import datetime, timezone, timedelta

from app.services.scheduler import run_pipeline_sync, progress_tracker, PipelineStageError
from app.models import SystemEvent, CloudResource

def test_pipeline_mandatory_stage_failure_status_based(db, monkeypatch):
    """
    Verify that if a mandatory stage like Preprocessing returns an error status dict,
    the pipeline halts immediately, records diagnostics, and sets progress tracker status to failed.
    """
    # Force SessionLocal to return our test SQLite db
    monkeypatch.setattr("app.services.scheduler.SessionLocal", lambda: db)
    
    # Mock AWS Collectors to succeed
    monkeypatch.setattr("app.collector.aws_collector.EC2Collector.sync", lambda self: {"status": "success"})
    monkeypatch.setattr("app.collector.aws_collector.S3Collector.sync", lambda self: {"status": "success"})
    monkeypatch.setattr("app.collector.aws_collector.LambdaCollector.sync", lambda self: {"status": "success"})
    
    # Mock Preprocessing to return an error dictionary
    mock_error_msg = "Disk write failure on temp partition"
    monkeypatch.setattr(
        "app.services.scheduler.preprocess_raw_telemetry",
        lambda db: {"status": "error", "error": mock_error_msg}
    )
    
    # Run the pipeline
    run_pipeline_sync()
    
    # Assertions on progress tracker
    assert progress_tracker.status == "failed"
    assert progress_tracker.failed_stage == "Preprocessing"
    assert progress_tracker.error_message == mock_error_msg
    assert progress_tracker.percentage_at_failure == 14
    assert "Collect Resources (EC2)" in progress_tracker.completed_stages
    assert "Rule Engine" in progress_tracker.skipped_stages
    assert "ROI Refresh" in progress_tracker.skipped_stages
    assert progress_tracker.stage_statuses["Preprocessing"] == "failed"
    assert progress_tracker.stage_statuses["Rule Engine"] == "skipped"
    
    # Verify SystemEvent is written
    sys_event = db.query(SystemEvent).filter(SystemEvent.engine == "SYSTEM", SystemEvent.status == "ERROR").first()
    assert sys_event is not None
    assert "Preprocessing" in sys_event.message
    assert mock_error_msg in sys_event.message


def test_pipeline_ai_analytics_recoverable_warning(db, monkeypatch):
    """
    Verify that if AI Analytics encounters a recoverable ML logic failure,
    the pipeline continues and finishes with 'completed_with_warnings' status.
    """
    monkeypatch.setattr("app.services.scheduler.SessionLocal", lambda: db)
    
    # Create an active EC2 instance to ensure AI Analytics loop is entered
    from app.tests.conftest import make_resource
    make_resource(db, "i-test-instance", "ec2", environment="development")
    
    # Mock all preceding and succeeding stages to succeed
    monkeypatch.setattr("app.collector.aws_collector.EC2Collector.sync", lambda self: {"status": "success"})
    monkeypatch.setattr("app.collector.aws_collector.S3Collector.sync", lambda self: {"status": "success"})
    monkeypatch.setattr("app.collector.aws_collector.LambdaCollector.sync", lambda self: {"status": "success"})
    monkeypatch.setattr("app.services.scheduler.preprocess_raw_telemetry", lambda db: {"status": "success"})
    monkeypatch.setattr("app.services.scheduler.evaluate_business_rules", lambda db: {"status": "success"})
    monkeypatch.setattr("app.services.scheduler.generate_remediation_decisions", lambda db: {"status": "success"})
    monkeypatch.setattr("app.services.scheduler.validate_decisions_against_policies", lambda db: {"status": "success"})
    monkeypatch.setattr("app.services.scheduler.calculate_roi_aggregates", lambda db: {"status": "success"})
    
    # Mock a metrics query returning some data
    from app.models import ProcessedMetric
    pm = ProcessedMetric(
        instance_id="i-test-instance",
        timestamp=datetime.now(timezone.utc),
        cpu_utilization=10.0,
        cpu_normalized=0.1,
        rolling_average_cpu=10.0,
        network_total_mb=0.1,
        cpu_load_category="Low",
        is_idle=False
    )
    db.add(pm)
    db.commit()

    # Mock one of the ML functions to raise a ValueError (recoverable error)
    def mock_predict_idle_probability(metrics):
        raise ValueError("ML model file 'idle_classifier.pkl' not found")
        
    monkeypatch.setattr("app.services.scheduler.predict_idle_probability", mock_predict_idle_probability)
    
    # Run the pipeline
    run_pipeline_sync()
    
    # Assertions on progress tracker for warning states
    assert progress_tracker.status == "completed_with_warnings"
    assert progress_tracker.stage_statuses["AI Analytics"] == "completed_with_warnings"
    assert len(progress_tracker.warnings) > 0
    assert "idle_classifier.pkl" in progress_tracker.warnings[0]["warning"]
    
    # Verify SystemEvent is written with WARNING
    sys_event = db.query(SystemEvent).filter(SystemEvent.engine == "AI_ANALYTICS", SystemEvent.status == "WARNING").first()
    assert sys_event is not None
    assert "completed with warnings" in sys_event.message


def test_pipeline_ai_analytics_fatal_db_error(db, monkeypatch):
    """
    Verify that if AI Analytics encounters a database access failure (fatal infrastructure error),
    the pipeline aborts immediately.
    """
    monkeypatch.setattr("app.services.scheduler.SessionLocal", lambda: db)
    
    # Mock preceding stages to succeed
    monkeypatch.setattr("app.collector.aws_collector.EC2Collector.sync", lambda self: {"status": "success"})
    monkeypatch.setattr("app.collector.aws_collector.S3Collector.sync", lambda self: {"status": "success"})
    monkeypatch.setattr("app.collector.aws_collector.LambdaCollector.sync", lambda self: {"status": "success"})
    monkeypatch.setattr("app.services.scheduler.preprocess_raw_telemetry", lambda db: {"status": "success"})
    monkeypatch.setattr("app.services.scheduler.evaluate_business_rules", lambda db: {"status": "success"})
    
    # Mock db.query to throw database error during AI Analytics Stage
    original_query = db.query
    def mock_query(model):
        from app.models import CloudResource
        # Trigger exception on CloudResource query in AI Analytics
        if model == CloudResource or model.__name__ == "CloudResource":
            raise RuntimeError("PostgreSQL connection terminated unexpectedly")
        return original_query(model)
        
    db.query = mock_query
    
    # Run the pipeline
    run_pipeline_sync()
    
    # Verify pipeline aborts as failed
    assert progress_tracker.status == "failed"
    assert progress_tracker.failed_stage == "AI Analytics"
    assert "connection terminated" in progress_tracker.error_message
