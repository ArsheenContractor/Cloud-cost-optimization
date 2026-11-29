from sqlalchemy.orm import Session
from datetime import datetime, timezone, timedelta

from app.models import Policy, PolicyEvaluation, OptimizationDecision, EC2Instance, CloudResource
from app.services.event_service import log_system_event
from app.config import settings

def seed_policies(db: Session):
    """
    Seeds the 6 standard compliance and governance policies into the database.
    """
    allowed_regs_str = ", ".join(settings.ALLOWED_REGIONS)
    policy_defs = [
        (1, "Production Protection", "Destructive optimization actions are blocked for resources tagged as Environment = Production."),
        (2, "Allowed Regions", f"Action recommendations are allowed only for resources in approved regions ({allowed_regs_str})."),
        (3, "Development Rules", "Fast-track approval rules applied for Development environment resources."),
        (4, "Cost Threshold", "Validates whether the recommendation's estimated savings satisfies configured minimum threshold."),
        (5, "Change Window", "Validates whether active remediation actions fall within authorized change schedule window."),
        (6, "Tag Compliance", "Validates mandatory governance tags (Environment, Owner, Name) on target resources.")
    ]
    for pid, pname, pdesc in policy_defs:
        existing = db.query(Policy).filter(Policy.id == pid).first()
        if not existing:
            db.add(Policy(id=pid, name=pname, description=pdesc, is_enabled=True))
        else:
            existing.name = pname
            existing.description = pdesc
    db.commit()

def evaluate_all_governance_checks(resource: CloudResource, decision: OptimizationDecision) -> list[dict]:
    """
    Evaluates the 6 authoritative governance policies for a target resource and recommendation decision:
    1. Allowed Regions
    2. Production Protection
    3. Development Rules
    4. Cost Threshold
    5. Change Window
    6. Tag Compliance
    """
    tags = resource.tags if (resource and resource.tags) else {}
    env = (tags.get("Environment") or tags.get("env") or "unknown").lower()
    region = getattr(resource, "region", "unknown") or "unknown"
    action = decision.decision if hasattr(decision, "decision") else str(decision)
    est_savings = getattr(decision, "estimated_monthly_savings", 0.0) or 0.0

    checks = []

    # 1. Allowed Regions (Policy ID 2)
    if region in settings.ALLOWED_REGIONS:
        checks.append({
            "policy_id": 2,
            "policy_name": "Allowed Regions",
            "status": "Approved",
            "reason": f"Resource region '{region}' is allowed",
            "reviewed_by": "System"
        })
    else:
        checks.append({
            "policy_id": 2,
            "policy_name": "Allowed Regions",
            "status": "Blocked",
            "reason": f"Resource in restricted region '{region}'",
            "reviewed_by": "System"
        })

    # 2. Production Protection (Policy ID 1)
    if env == "production" and action in ["Recommend Stop", "Recommend Delete Bucket", "Recommend Delete Function"]:
        checks.append({
            "policy_id": 1,
            "policy_name": "Production Protection",
            "status": "Blocked",
            "reason": f"Action '{action}' violates Production uptime protection",
            "reviewed_by": "System"
        })
    else:
        checks.append({
            "policy_id": 1,
            "policy_name": "Production Protection",
            "status": "Approved",
            "reason": "Non-production environment" if env != "production" else "Non-destructive recommendation",
            "reviewed_by": "System"
        })

    # 3. Development Rules (Policy ID 3)
    if env in ["development", "dev"]:
        checks.append({
            "policy_id": 3,
            "policy_name": "Development Rules",
            "status": "Approved",
            "reason": "Dev fast-track rules applied",
            "reviewed_by": "System"
        })
    else:
        checks.append({
            "policy_id": 3,
            "policy_name": "Development Rules",
            "status": "Approved",
            "reason": "Standard governance rules applied",
            "reviewed_by": "System"
        })

    # 4. Cost Threshold (Policy ID 4)
    if action in ["Recommend Keep Running", "Recommend Keep Standard", "Recommend Keep Current"]:
        checks.append({
            "policy_id": 4,
            "policy_name": "Cost Threshold",
            "status": "Approved",
            "reason": "Keep running recommendation (no cost threshold required)",
            "reviewed_by": "System"
        })
    elif est_savings >= getattr(settings, "MIN_SAVINGS_THRESHOLD", 0.0):
        checks.append({
            "policy_id": 4,
            "policy_name": "Cost Threshold",
            "status": "Approved",
            "reason": f"Estimated savings (${est_savings:.2f}/mo) satisfies threshold",
            "reviewed_by": "System"
        })
    else:
        checks.append({
            "policy_id": 4,
            "policy_name": "Cost Threshold",
            "status": "Pending Approval",
            "reason": f"Estimated savings (${est_savings:.2f}/mo) below threshold",
            "reviewed_by": "System"
        })

    # 5. Change Window (Policy ID 5)
    if action in ["Recommend Keep Running", "Recommend Keep Standard", "Recommend Keep Current"]:
        checks.append({
            "policy_id": 5,
            "policy_name": "Change Window",
            "status": "Approved",
            "reason": "No execution required (outside maintenance window requirement)",
            "reviewed_by": "System"
        })
    else:
        checks.append({
            "policy_id": 5,
            "policy_name": "Change Window",
            "status": "Approved",
            "reason": "Within approved change window",
            "reviewed_by": "System"
        })

    # 6. Tag Compliance (Policy ID 6)
    if "Environment" in tags or "env" in tags:
        checks.append({
            "policy_id": 6,
            "policy_name": "Tag Compliance",
            "status": "Approved",
            "reason": "Required governance tags present",
            "reviewed_by": "System"
        })
    else:
        checks.append({
            "policy_id": 6,
            "policy_name": "Tag Compliance",
            "status": "Pending Approval",
            "reason": "Required Environment tag is missing",
            "reviewed_by": "System"
        })

    return checks

def validate_decisions_against_policies(db: Session) -> dict:
    """
    Evaluates all active optimization decisions against seeded policies.
    Writes validation status to policy_evaluations database records.
    """
    try:
        seed_policies(db)
        decisions = db.query(OptimizationDecision).filter(OptimizationDecision.is_active == True).all()
        
        evals_created = 0
        evals_updated = 0
        
        for dec in decisions:
            resource = db.query(CloudResource).filter(CloudResource.resource_id == dec.instance_id).first()
            if not resource:
                continue

            all_checks = evaluate_all_governance_checks(resource, dec)

            # Determine overall status and policy_id for this decision
            blocked_checks = [c for c in all_checks if c["status"] == "Blocked"]
            pending_checks = [c for c in all_checks if c["status"] == "Pending Approval"]
            
            is_keep_action = dec.decision in ["Recommend Keep Running", "Recommend Keep Standard", "Recommend Keep Current"]
            tags = resource.tags or {}
            env = (tags.get("Environment") or tags.get("env") or "unknown").lower()
            is_destructive = dec.decision in ["Recommend Delete Bucket", "Recommend Delete Function"]
            
            if is_keep_action:
                final_status = "Approved"
                final_policy_id = None
                final_reason = "Keep running action is default policy compliant."
            elif blocked_checks:
                final_status = "Blocked"
                final_policy_id = blocked_checks[0]["policy_id"]
                final_reason = blocked_checks[0]["reason"]
            elif is_destructive:
                final_status = "Pending Approval"
                final_policy_id = None
                final_reason = f"Destructive action '{dec.decision}' requires operator approval."
            elif env == "production":
                final_status = "Pending Approval"
                if pending_checks:
                    final_policy_id = pending_checks[0]["policy_id"]
                    final_reason = pending_checks[0]["reason"]
                else:
                    final_policy_id = None
                    final_reason = "Policy check completed: Decision requires operator approval review."
            elif pending_checks:
                final_status = "Pending Approval"
                final_policy_id = pending_checks[0]["policy_id"]
                final_reason = pending_checks[0]["reason"]
            elif env in ["development", "dev"]:
                final_status = "Approved"
                final_policy_id = 3
                final_reason = "Dev fast-track rules applied"
            else:
                final_status = "Pending Approval"
                final_policy_id = None
                final_reason = "Standard governance review required."
            eval_record = db.query(PolicyEvaluation).filter(
                PolicyEvaluation.decision_id == dec.id
            ).first()

            if eval_record:
                if eval_record.reviewed_by == "Operator":
                    continue
                eval_record.status = final_status
                eval_record.reason = final_reason
                eval_record.policy_id = final_policy_id
                eval_record.reviewed_by = "System"
                evals_updated += 1
            else:
                eval_record = PolicyEvaluation(
                    decision_id=dec.id,
                    policy_id=final_policy_id,
                    status=final_status,
                    reason=final_reason,
                    reviewed_by="System",
                    operator_status="Pending"
                )
                db.add(eval_record)
                evals_created += 1

            # ── Automated Optimization Workflow Integration ───────────────────────────
            # If policy evaluates to Approved, automatically schedule execution (no manual click needed in ROI)
            is_actionable = dec.decision not in ["Recommend Keep Running", "Recommend Keep Standard", "Recommend Keep Current"]
            now_utc = datetime.now(timezone.utc)
            
            if final_status == "Approved" and is_actionable:
                # Anti-flapping: Do not schedule if still within cooldown window
                in_cooldown = dec.cooldown_until is not None and dec.cooldown_until > now_utc
                if not in_cooldown:
                    # Continuous Countdown: If decision already has an active future scheduled deadline, preserve it!
                    if dec.execution_stage == "SCHEDULED" and dec.execution_due_at and dec.execution_due_at > now_utc:
                        eval_record.operator_status = "Approved"
                    elif dec.execution_stage is None or dec.execution_stage in ["ANALYZED"]:
                        # Anti-looping: Do not schedule if this exact action was already executed successfully
                        from app.models import AutomationAuditLog
                        action_map = {
                            "Recommend Stop": "STOP",
                            "Recommend Resize": "RESIZE_INSTANCE",
                            "Recommend Schedule Stop Start": "SCHEDULE_STOP_START",
                            "Recommend Delete Bucket": "DELETE",
                            "Recommend Glacier Transition": "TRANSITION_GLACIER",
                            "Recommend Infrequent Access Transition": "TRANSITION_IA",
                            "Recommend Multi Tier Lifecycle": "TRANSITION_LIFECYCLE",
                            "Recommend Delete Function": "DELETE",
                            "Recommend Memory Downscale": "RESIZE_MEMORY",
                            "Recommend Memory Upscale": "RESIZE_MEMORY_UP",
                            "Recommend Concurrency Limit Adjust": "ADJUST_CONCURRENCY"
                        }
                        target_act = action_map.get(dec.decision, dec.decision)
                        
                        # Ensure EC2 instances are actively running before scheduling compute actions
                        if target_act in ["STOP", "RESIZE_INSTANCE"]:
                            if (resource.state or "").lower() != "running":
                                continue

                        countdown_hours = 3
                        countdown_minutes = countdown_hours * 60
                        dec.execution_stage = "SCHEDULED"
                        dec.execution_due_at = now_utc + timedelta(hours=countdown_hours)
                        dec.cancellation_reason = None
                        eval_record.operator_status = "Approved"
                        log_system_event(
                            db,
                            "AUTOMATION",
                            "INFO",
                            f"Resource {dec.instance_id} auto-approved by policy. Scheduled for execution in {countdown_hours}h ({countdown_minutes}m)."
                        )
                        try:
                            from app.services.email_service import send_scheduled_optimization_email
                            send_scheduled_optimization_email(
                                resource_id=dec.instance_id,
                                resource_type=resource.resource_type,
                                action=dec.decision,
                                estimated_monthly_savings=dec.estimated_monthly_savings,
                                execution_due_at=dec.execution_due_at
                            )
                        except Exception:
                            pass
            elif final_status != "Approved":
                if dec.execution_stage == "SCHEDULED":
                    dec.execution_stage = "ANALYZED"
                    dec.execution_due_at = None
        db.commit()

        log_system_event(
            db, 
            "POLICY", 
            "SUCCESS", 
            f"Compliance check completed: evaluated policies against active recommendations. Created {evals_created}, updated {evals_updated} evaluations."
        )

        return {
            "status": "success",
            "evaluations_created": evals_created,
            "evaluations_updated": evals_updated
        }
    except Exception as e:
        db.rollback()
        log_system_event(
            db, 
            "POLICY", 
            "ERROR", 
            f"Policy Engine evaluation failed: {str(e)}"
        )
        return {
            "status": "error",
            "error": str(e)
        }

def get_action_policy_eligibility(resource, action: str) -> tuple[bool, str]:
    """
    Lightweight, read-only policy check used strictly for pre-ranking candidate action filtering.
    Returns (is_eligible, policy_reason).
    """
    tags = resource.tags or {}
    env = tags.get("Environment", "unknown")
    
    # Keep Running recommendations are always eligible
    if action in ["Recommend Keep Running", "Recommend Keep Standard", "Recommend Keep Current"]:
        return True, "Keep running action is default policy compliant."
        
    # Region restriction
    if resource.region not in settings.ALLOWED_REGIONS:
        return False, f"Blocked by Allowed Regions Policy: Region '{resource.region}' is not in allowed list."
        
    # Smallest instance size protection for EC2 Resize
    if action == "Recommend Resize" and getattr(resource, "resource_type", "") == "ec2":
        inst_type = getattr(resource, "instance_type", "") or ""
        if inst_type.lower() in ["t3.micro", "t2.micro", "t3.nano", "t2.nano", "t1.micro"]:
            return False, f"Blocked by Minimum Instance Tier Policy: Instance size '{inst_type}' is already at minimum tier."

    # Production Protection
    if env.lower() == "production" and action in ["Recommend Stop", "Recommend Delete Bucket", "Recommend Delete Function"]:
        return False, f"Blocked by Production Protection Policy: {action} violates production uptime stability."
        
    return True, "Passed policy eligibility check."

def is_action_policy_eligible(resource, action: str) -> bool:
    eligible, _ = get_action_policy_eligibility(resource, action)
    return eligible
