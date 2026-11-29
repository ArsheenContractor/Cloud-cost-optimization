import asyncio
import logging
import time
from datetime import datetime, timezone, timedelta
from app.database import WorkerSessionLocal as SessionLocal
from app.collector.aws_collector import sync_aws_data
from app.preprocessing.data_processor import preprocess_raw_telemetry
from app.rules.rule_evaluator import evaluate_business_rules
from app.decision.decision_engine import generate_remediation_decisions
from app.policy.policy_engine import validate_decisions_against_policies
from app.automation.automation_engine import calculate_roi_aggregates
from app.services.event_service import log_system_event
from app.analytics import (
    detect_cpu_anomalies,
    predict_idle_probability,
    predict_future_cost,
    forecast_cpu_usage
)
from app.models import EC2Instance, ProcessedMetric
from app.config import settings

logger = logging.getLogger("app.scheduler")

class PipelineStageError(Exception):
    def __init__(self, stage_name: str, message: str):
        super().__init__(f"Stage '{stage_name}' failed: {message}")
        self.stage_name = stage_name
        self.message = message

class PipelineProgressTracker:
    def __init__(self):
        self.status = "idle"  # "idle", "running", "completed", "completed_with_warnings", "failed"
        self.current_stage = None  # stage name
        self.percentage = 0
        self.error = None
        self.timings = {}
        self.total_duration_ms = 0
        
        # Diagnostic fields for failure
        self.failed_stage = None
        self.completed_stages = []
        self.skipped_stages = []
        self.percentage_at_failure = None
        self.error_message = None
        
        # Warnings and degraded statuses
        self.warnings = []  # List of {"stage": str, "warning": str}
        self.stage_statuses = {}  # Dict of {stage_name: "completed" | "completed_with_warnings" | "failed" | "skipped"}
        
        # Extended fields for last run
        self.last_run_timestamp = None
        self.last_run_status = None
        self.last_run_duration_ms = None

progress_tracker = PipelineProgressTracker()

def execute_stage(stage_name: str, func, *args, **kwargs):
    """
    Executes a pipeline stage function, handling both exception-raising and status-based return contracts.
    """
    try:
        res = func(*args, **kwargs)
        if isinstance(res, dict) and res.get("status") == "error":
            raise PipelineStageError(stage_name, res.get("error", "Unknown error occurred."))
        return res
    except PipelineStageError:
        raise
    except Exception as e:
        raise PipelineStageError(stage_name, str(e))

def process_due_scheduled_automations(db: SessionLocal):
    """
    Scans for decisions in 'SCHEDULED' stage whose countdown has expired (execution_due_at <= now()).
    Performs Just-in-Time (JIT) safety verification.
    If safe -> executes action automatically.
    If activity detected -> aborts, sets 'ABORTED_SPIKE' and 6-hour anti-flapping cooldown.
    """
    try:
        from app.models import OptimizationDecision
        from app.automation.jit_evaluator import perform_jit_reanalysis
        from app.automation.automation_engine import execute_instance_stop, log_audit
        from app.services.event_service import log_system_event

        now_utc = datetime.now(timezone.utc)
        due_decisions = db.query(OptimizationDecision).filter(
            OptimizationDecision.execution_stage == "SCHEDULED",
            OptimizationDecision.execution_due_at <= now_utc,
            OptimizationDecision.is_active == True,
            ~OptimizationDecision.instance_id.like("synth-%")
        ).all()

        for dec in due_decisions:
            dec.execution_stage = "EXECUTING"
            db.commit()

            jit_result = perform_jit_reanalysis(db, dec)

            if not jit_result["safe"]:
                dec.execution_stage = "ABORTED_SPIKE"
                dec.cancellation_reason = jit_result["reason"]
                dec.cooldown_until = now_utc + timedelta(hours=6)
                dec.execution_due_at = None
                db.commit()

                log_audit(
                    db=db,
                    instance_id=dec.instance_id,
                    action=dec.decision,
                    status="BLOCKED",
                    execution_type="AUTOMATED",
                    operator="System-JIT",
                    details=jit_result["reason"]
                )
                log_system_event(
                    db=db,
                    engine="AUTOMATION",
                    status="WARNING",
                    message=f"Auto-execution aborted for {dec.instance_id}: {jit_result['reason']}"
                )
            else:
                res = execute_instance_stop(
                    instance_id=dec.instance_id,
                    operator="System-Auto",
                    db=db,
                    execution_type="AUTOMATED"
                )
                if res.get("status") == "SUCCESS":
                    dec.execution_stage = "EXECUTED"
                    dec.is_active = False
                    dec.cancellation_reason = None
                    dec.execution_due_at = None
                    db.commit()
                    log_system_event(
                        db=db,
                        engine="AUTOMATION",
                        status="SUCCESS",
                        message=f"Auto-execution completed successfully for {dec.instance_id} ({dec.decision})."
                    )
                else:
                    dec.execution_stage = "FAILED"
                    dec.cancellation_reason = res.get("reason", "Execution failed.")
                    db.commit()
    except Exception as e:
        logger.error(f"Error processing due scheduled automations: {e}", exc_info=True)

def run_pipeline_sync():
    """
    Synchronously executes the complete pipeline in sequence:
    Collect Resources -> Preprocessing -> Rule Engine -> AI Analytics -> Decision Engine -> Policy Engine -> ROI Refresh
    """
    if progress_tracker.status == "running":
        logger.warning("Pipeline is already running, skipping execution.")
        return

    db = SessionLocal()
    start_time = time.time()
    try:
        progress_tracker.status = "running"
        progress_tracker.error = None
        progress_tracker.timings = {}
        progress_tracker.total_duration_ms = 0
        progress_tracker.percentage = 0
        progress_tracker.failed_stage = None
        progress_tracker.completed_stages = []
        progress_tracker.skipped_stages = []
        progress_tracker.percentage_at_failure = None
        progress_tracker.error_message = None
        progress_tracker.warnings = []
        progress_tracker.stage_statuses = {}

        # Stage 1: Collect Resources
        progress_tracker.current_stage = "Collect Resources (EC2)"
        progress_tracker.percentage = 2
        sync_start = time.time()
        
        is_mock = settings.is_aws_mock_mode()
        from app.collector.aws_collector import EC2Collector, S3Collector, LambdaCollector
        
        execute_stage("Collect Resources (EC2)", EC2Collector(db, is_mock).sync)
        progress_tracker.completed_stages.append("Collect Resources (EC2)")
        progress_tracker.stage_statuses["Collect Resources (EC2)"] = "completed"
        
        progress_tracker.current_stage = "Collect Resources (S3)"
        progress_tracker.percentage = 6
        execute_stage("Collect Resources (S3)", S3Collector(db, is_mock).sync)
        progress_tracker.completed_stages.append("Collect Resources (S3)")
        progress_tracker.stage_statuses["Collect Resources (S3)"] = "completed"
        
        progress_tracker.current_stage = "Collect Resources (Lambda)"
        progress_tracker.percentage = 10
        execute_stage("Collect Resources (Lambda)", LambdaCollector(db, is_mock).sync)
        progress_tracker.completed_stages.append("Collect Resources (Lambda)")
        progress_tracker.stage_statuses["Collect Resources (Lambda)"] = "completed"
        
        progress_tracker.timings["collect_resources"] = round((time.time() - sync_start) * 1000, 2)

        # Stage 2: Preprocessing
        progress_tracker.current_stage = "Preprocessing"
        progress_tracker.percentage = 14
        preprocess_start = time.time()
        execute_stage("Preprocessing", preprocess_raw_telemetry, db)
        progress_tracker.completed_stages.append("Preprocessing")
        progress_tracker.stage_statuses["Preprocessing"] = "completed"
        progress_tracker.timings["preprocessing"] = round((time.time() - preprocess_start) * 1000, 2)

        # Stage 3: Rule Engine
        progress_tracker.current_stage = "Rule Engine"
        progress_tracker.percentage = 28
        rules_start = time.time()
        execute_stage("Rule Engine", evaluate_business_rules, db)
        progress_tracker.completed_stages.append("Rule Engine")
        progress_tracker.stage_statuses["Rule Engine"] = "completed"
        progress_tracker.timings["rule_engine"] = round((time.time() - rules_start) * 1000, 2)

        # Stage 4: AI Analytics (ML logic errors are warnings; DB/SQL errors are fatal)
        progress_tracker.current_stage = "AI Analytics"
        progress_tracker.percentage = 42
        ai_start = time.time()
        
        try:
            instances = db.query(EC2Instance).all()
        except Exception as db_err:
            raise PipelineStageError("AI Analytics", f"Database access failed: {db_err}")
            
        time_window = datetime.now(timezone.utc) - timedelta(hours=24)
        ai_stage_warning = False
        ai_stage_errors = []
        
        # Batch-load all ProcessedMetric records for all instances within the time window
        try:
            instance_ids = [inst.instance_id for inst in instances]
            all_metrics = db.query(ProcessedMetric).filter(
                ProcessedMetric.instance_id.in_(instance_ids),
                ProcessedMetric.timestamp >= time_window
            ).all()
            
            # Group metrics by instance_id in memory
            metrics_by_instance = {}
            for m in all_metrics:
                metrics_by_instance.setdefault(m.instance_id, []).append(m)
        except Exception as db_err:
            raise PipelineStageError("AI Analytics", f"Batch querying ProcessedMetric failed: {db_err}")

        for inst in instances:
            metrics = metrics_by_instance.get(inst.instance_id, [])
            if metrics:
                try:
                    detect_cpu_anomalies(metrics)
                    predict_idle_probability(metrics)
                    predict_future_cost(inst.instance_type, inst.state, metrics)
                    forecast_cpu_usage(metrics)
                except Exception as ml_err:
                    ai_stage_warning = True
                    warning_msg = f"Recoverable ML analytics failure for resource {inst.instance_id}: {ml_err}"
                    logger.warning(warning_msg)
                    ai_stage_errors.append({"resource_id": inst.instance_id, "error": str(ml_err)})
                    progress_tracker.warnings.append({
                        "stage": "AI Analytics",
                        "warning": warning_msg
                    })

        progress_tracker.completed_stages.append("AI Analytics")
        if ai_stage_warning:
            progress_tracker.stage_statuses["AI Analytics"] = "completed_with_warnings"
            log_system_event(
                db,
                "AI_ANALYTICS",
                "WARNING",
                f"AI Analytics completed with warnings. Recoverable ML logic errors occurred on {len(ai_stage_errors)} resources."
            )
        else:
            progress_tracker.stage_statuses["AI Analytics"] = "completed"
            
        progress_tracker.timings["ai_analytics"] = round((time.time() - ai_start) * 1000, 2)

        # Stage 5: Decision Engine
        progress_tracker.current_stage = "Decision Engine"
        progress_tracker.percentage = 57
        decisions_start = time.time()
        execute_stage("Decision Engine", generate_remediation_decisions, db)
        progress_tracker.completed_stages.append("Decision Engine")
        progress_tracker.stage_statuses["Decision Engine"] = "completed"
        progress_tracker.timings["decision_engine"] = round((time.time() - decisions_start) * 1000, 2)

        # Stage 6: Policy Engine
        progress_tracker.current_stage = "Policy Engine"
        progress_tracker.percentage = 71
        policy_start = time.time()
        execute_stage("Policy Engine", validate_decisions_against_policies, db)
        progress_tracker.completed_stages.append("Policy Engine")
        progress_tracker.stage_statuses["Policy Engine"] = "completed"
        progress_tracker.timings["policy_engine"] = round((time.time() - policy_start) * 1000, 2)

        # Stage 7: ROI Refresh
        progress_tracker.current_stage = "ROI Refresh"
        progress_tracker.percentage = 85
        roi_start = time.time()
        execute_stage("ROI Refresh", calculate_roi_aggregates, db)
        progress_tracker.completed_stages.append("ROI Refresh")
        progress_tracker.stage_statuses["ROI Refresh"] = "completed"
        progress_tracker.timings["roi_refresh"] = round((time.time() - roi_start) * 1000, 2)

        # Stage 8: Process Due Scheduled Automations (JIT Verification & Execution)
        try:
            process_due_scheduled_automations(db)
        except Exception as auto_err:
            logger.warning(f"Error during scheduled automations processing: {auto_err}")

        total_duration = round((time.time() - start_time) * 1000, 2)
        progress_tracker.total_duration_ms = total_duration
        progress_tracker.percentage = 100
        
        if progress_tracker.warnings:
            progress_tracker.status = "completed_with_warnings"
            progress_tracker.last_run_status = "completed_with_warnings"
            msg = f"System Orchestrator: completed complete pipeline execution with warnings in {total_duration}ms."
            status_event = "WARNING"
        else:
            progress_tracker.status = "completed"
            progress_tracker.last_run_status = "completed"
            msg = f"System Orchestrator: completed complete pipeline execution in {total_duration}ms."
            status_event = "SUCCESS"

        progress_tracker.current_stage = "Completed"
        progress_tracker.last_run_timestamp = datetime.now(timezone.utc).isoformat()
        progress_tracker.last_run_duration_ms = total_duration

        log_system_event(db, "SYSTEM", status_event, msg)

    except PipelineStageError as e:
        total_duration = round((time.time() - start_time) * 1000, 2)
        progress_tracker.status = "failed"
        progress_tracker.error = str(e)
        progress_tracker.failed_stage = e.stage_name
        progress_tracker.percentage_at_failure = progress_tracker.percentage
        progress_tracker.error_message = e.message
        
        all_stages = [
            "Collect Resources (EC2)",
            "Collect Resources (S3)",
            "Collect Resources (Lambda)",
            "Preprocessing",
            "Rule Engine",
            "AI Analytics",
            "Decision Engine",
            "Policy Engine",
            "ROI Refresh"
        ]
        
        try:
            failed_idx = all_stages.index(e.stage_name)
            progress_tracker.skipped_stages = all_stages[failed_idx + 1:]
        except ValueError:
            progress_tracker.skipped_stages = []

        progress_tracker.last_run_timestamp = datetime.now(timezone.utc).isoformat()
        progress_tracker.last_run_status = "failed"
        progress_tracker.last_run_duration_ms = total_duration

        progress_tracker.stage_statuses[e.stage_name] = "failed"
        for skipped in progress_tracker.skipped_stages:
            progress_tracker.stage_statuses[skipped] = "skipped"

        diagnostics = {
            "failed_stage": progress_tracker.failed_stage,
            "completed_stages": progress_tracker.completed_stages,
            "skipped_stages": progress_tracker.skipped_stages,
            "percentage_at_failure": progress_tracker.percentage_at_failure,
            "error_message": progress_tracker.error_message
        }

        try:
            db.rollback()
        except Exception:
            pass

        logger.exception(f"Orchestration pipeline failed at stage '{e.stage_name}': {e.message}")
        try:
            log_system_event(
                db,
                "SYSTEM",
                "ERROR",
                f"System orchestration pipeline failed at stage '{e.stage_name}': {e.message}. Diagnostics: {diagnostics}"
            )
        except Exception:
            pass

    except Exception as e:
        total_duration = round((time.time() - start_time) * 1000, 2)
        progress_tracker.status = "failed"
        progress_tracker.error = str(e)
        progress_tracker.error_message = str(e)
        progress_tracker.percentage_at_failure = progress_tracker.percentage
        progress_tracker.failed_stage = progress_tracker.current_stage

        try:
            db.rollback()
        except Exception:
            pass

        logger.exception(f"Orchestration pipeline failed unexpectedly: {e}")
        try:
            log_system_event(
                db,
                "SYSTEM",
                "ERROR",
                f"System orchestration pipeline failed unexpectedly: {str(e)}"
            )
        except Exception:
            pass
    finally:
        db.close()


class ConfigurableScheduler:
    def __init__(self):
        self.enabled = settings.SCHEDULER_ENABLED
        self.interval_seconds = settings.SCHEDULER_INTERVAL_SECONDS
        self.task = None
        self._loop_running = False
        self.load_settings()

    def load_settings(self):
        import os
        import json
        CONFIG_FILE = os.path.join(os.path.dirname(__file__), "scheduler_settings.json")
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, "r") as f:
                    config = json.load(f)
                    self.enabled = config.get("enabled", self.enabled)
                    self.interval_seconds = config.get("interval_seconds", self.interval_seconds)
                logger.info(f"Loaded scheduler settings: enabled={self.enabled}, interval_seconds={self.interval_seconds}")
            except Exception as e:
                logger.error(f"Failed to load scheduler settings: {e}")

    def save_settings(self):
        import os
        import json
        CONFIG_FILE = os.path.join(os.path.dirname(__file__), "scheduler_settings.json")
        try:
            with open(CONFIG_FILE, "w") as f:
                json.dump({
                    "enabled": self.enabled,
                    "interval_seconds": self.interval_seconds
                }, f)
            logger.info(f"Saved scheduler settings: enabled={self.enabled}, interval_seconds={self.interval_seconds}")
        except Exception as e:
            logger.error(f"Failed to save scheduler settings: {e}")

    def update_settings(self, enabled: bool, interval_seconds: int):
        self.enabled = enabled
        self.interval_seconds = interval_seconds
        self.save_settings()
        if self._loop_running:
            logger.info("Scheduler settings updated. Restarting loop task immediately.")
            if self.task:
                self.task.cancel()
                self.task = None
            self.task = asyncio.create_task(self._scheduler_loop())

    def start(self):
        if self.task and not self.task.done():
            logger.info("Scheduler: Task already running. Cancelling existing task.")
            self.task.cancel()
            self.task = None

        self._loop_running = True
        self.task = asyncio.create_task(self._scheduler_loop())
        logger.info("Scheduler started.")
        try:
            db = SessionLocal()
            log_system_event(
                db,
                "SCHEDULER",
                "INFO",
                f"Scheduler started with interval of {self.interval_seconds}s ({self.interval_seconds // 60}m)."
            )
            db.close()
        except Exception:
            pass

    def stop(self):
        self._loop_running = False
        if self.task:
            self.task.cancel()
            self.task = None
        logger.info("Scheduler stopped.")
        try:
            db = SessionLocal()
            log_system_event(
                db,
                "SCHEDULER",
                "INFO",
                "Scheduler stopped."
            )
            db.close()
        except Exception:
            pass

    async def _scheduler_loop(self):
        start_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
        logger.info(f"[SCHEDULER LIFECYCLE] Scheduler started at {start_iso} (Interval: {self.interval_seconds}s).")
        
        while self._loop_running:
            try:
                now_dt = datetime.now(timezone.utc)
                next_exec_dt = now_dt + timedelta(seconds=self.interval_seconds)
                iso_next = next_exec_dt.strftime("%Y-%m-%d %H:%M:%S UTC")
                
                logger.info(f"[SCHEDULER LIFECYCLE] Next execution scheduled for {iso_next} (waiting {self.interval_seconds}s).")
                try:
                    db = SessionLocal()
                    log_system_event(
                        db,
                        "SCHEDULER",
                        "INFO",
                        f"Next execution scheduled for {iso_next} (waiting {self.interval_seconds}s)."
                    )
                    db.close()
                except Exception:
                    pass

                # Wait for interval duration, periodically checking for due automations every 10s
                elapsed = 0
                while elapsed < self.interval_seconds and self._loop_running:
                    step = min(10, self.interval_seconds - elapsed)
                    await asyncio.sleep(step)
                    elapsed += step
                    try:
                        tick_db = SessionLocal()
                        await asyncio.to_thread(process_due_scheduled_automations, tick_db)
                        tick_db.close()
                    except Exception as tick_err:
                        logger.warning(f"Error checking due automations during interval tick: {tick_err}")
                
                if not self._loop_running:
                    break

                if not self.enabled:
                    logger.info("[SCHEDULER LIFECYCLE] Scheduler is disabled. Skipping auto-sync.")
                    continue

                if progress_tracker.status == "running":
                    logger.info("[SCHEDULER LIFECYCLE] Skipping scheduled execution: another pipeline run is currently in progress.")
                    try:
                        db = SessionLocal()
                        log_system_event(
                            db,
                            "SCHEDULER",
                            "INFO",
                            "Skipping scheduled execution: pipeline orchestration is already in progress."
                        )
                        db.close()
                    except Exception:
                        pass
                    continue

                # Execution Phase
                exec_start_dt = datetime.now(timezone.utc)
                iso_exec_start = exec_start_dt.strftime("%Y-%m-%d %H:%M:%S UTC")
                logger.info(f"[SCHEDULER LIFECYCLE] Execution started at {iso_exec_start}.")
                try:
                    db = SessionLocal()
                    log_system_event(
                        db,
                        "SCHEDULER",
                        "INFO",
                        f"Pipeline execution started by background scheduler at {iso_exec_start}."
                    )
                    db.close()
                except Exception:
                    pass

                sync_start_t = time.time()
                try:
                    await asyncio.to_thread(run_pipeline_sync)
                    duration_s = round(time.time() - sync_start_t, 2)
                    exec_comp_dt = datetime.now(timezone.utc)
                    iso_exec_comp = exec_comp_dt.strftime("%Y-%m-%d %H:%M:%S UTC")
                    
                    logger.info(f"[SCHEDULER LIFECYCLE] Execution completed at {iso_exec_comp} (Duration: {duration_s}s).")
                    try:
                        db = SessionLocal()
                        log_system_event(
                            db,
                            "SCHEDULER",
                            "SUCCESS",
                            f"Pipeline execution completed successfully at {iso_exec_comp} (Duration: {duration_s}s)."
                        )
                        db.close()
                    except Exception:
                        pass
                except Exception as e:
                    exec_fail_dt = datetime.now(timezone.utc)
                    iso_exec_fail = exec_fail_dt.strftime("%Y-%m-%d %H:%M:%S UTC")
                    logger.error(f"[SCHEDULER LIFECYCLE] Execution failed at {iso_exec_fail}: {e}", exc_info=True)
                    try:
                        db = SessionLocal()
                        log_system_event(
                            db,
                            "SCHEDULER",
                            "ERROR",
                            f"Pipeline execution failed at {iso_exec_fail}: {str(e)}"
                        )
                        db.close()
                    except Exception:
                        pass

            except asyncio.CancelledError:
                logger.info("[SCHEDULER LIFECYCLE] Scheduler background loop cancelled.")
                break
            except Exception as e:
                logger.error(f"[SCHEDULER LIFECYCLE] Exception inside scheduler loop: {e}", exc_info=True)
                await asyncio.sleep(5)


scheduler_service = ConfigurableScheduler()
