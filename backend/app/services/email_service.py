import os
import smtplib
import logging
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime

from app.config import settings

logger = logging.getLogger("app.services.email")

def send_scheduled_optimization_email(
    resource_id: str,
    resource_type: str,
    action: str,
    estimated_monthly_savings: float,
    execution_due_at: datetime,
    admin_email: str = None
) -> bool:
    """
    Sends a formatted notification email to the cloud administrator
    alerting them of a scheduled optimization action and countdown timer.
    """
    recipient = admin_email or settings.DESIGNATED_ADMIN_EMAIL
    if not recipient:
        logger.info("No designated admin email configured; skipping email dispatch.")
        return False

    smtp_host = os.getenv("SMTP_HOST")
    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    smtp_user = os.getenv("SMTP_USER")
    smtp_password = os.getenv("SMTP_PASSWORD")
    sender_email = os.getenv("SMTP_FROM_EMAIL", "notifications@cloudoptimizer.local")

    subject = f"[Action Scheduled] Auto-Optimization for {resource_id} ({action})"
    due_str = execution_due_at.strftime("%Y-%m-%d %H:%M:%S UTC")

    html_content = f"""
    <html>
      <body style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; background-color: #080b11; color: #f1f5f9; padding: 24px;">
        <div style="max-width: 600px; margin: 0 auto; background: #121826; border: 1px solid rgba(255,255,255,0.1); border-radius: 12px; padding: 24px;">
          <h2 style="color: #60a5fa; margin-top: 0;">⚡ Cloud Optimization Scheduled</h2>
          <p style="color: #cbd5e1; font-size: 14px; line-height: 1.5;">
            An underutilized workload has been approved by governance policies and is scheduled for automated remediation.
          </p>
          <table style="width: 100%; border-collapse: collapse; margin: 18px 0; font-size: 13px;">
            <tr>
              <td style="padding: 8px 0; color: #94a3b8; border-bottom: 1px solid rgba(255,255,255,0.06);">Resource ID:</td>
              <td style="padding: 8px 0; font-weight: bold; color: #f1f5f9; border-bottom: 1px solid rgba(255,255,255,0.06);">{resource_id}</td>
            </tr>
            <tr>
              <td style="padding: 8px 0; color: #94a3b8; border-bottom: 1px solid rgba(255,255,255,0.06);">Service Type:</td>
              <td style="padding: 8px 0; font-weight: bold; color: #60a5fa; text-transform: uppercase; border-bottom: 1px solid rgba(255,255,255,0.06);">{resource_type}</td>
            </tr>
            <tr>
              <td style="padding: 8px 0; color: #94a3b8; border-bottom: 1px solid rgba(255,255,255,0.06);">Proposed Action:</td>
              <td style="padding: 8px 0; font-weight: bold; color: #fbbf24; border-bottom: 1px solid rgba(255,255,255,0.06);">{action}</td>
            </tr>
            <tr>
              <td style="padding: 8px 0; color: #94a3b8; border-bottom: 1px solid rgba(255,255,255,0.06);">Projected Savings:</td>
              <td style="padding: 8px 0; font-weight: bold; color: #34d399; border-bottom: 1px solid rgba(255,255,255,0.06);">+${estimated_monthly_savings:.2f} / month</td>
            </tr>
            <tr>
              <td style="padding: 8px 0; color: #94a3b8;">Scheduled Execution:</td>
              <td style="padding: 8px 0; font-weight: bold; color: #f87171;">{due_str}</td>
            </tr>
          </table>
          <div style="background: rgba(59, 130, 246, 0.1); border-left: 4px solid #60a5fa; padding: 12px 16px; border-radius: 6px; margin: 16px 0;">
            <p style="color: #93c5fd; font-size: 13px; font-weight: 600; margin: 0 0 4px 0;">ℹ️ No Action Required If You Agree</p>
            <p style="color: #cbd5e1; font-size: 12px; margin: 0; line-height: 1.4;">
              If you are satisfied with this optimization, you can safely ignore this email. The system will automatically execute the action at the scheduled time after fresh telemetry re-analysis. You only need to intervene if you wish to cancel.
            </p>
          </div>
          <p style="color: #94a3b8; font-size: 12px; line-height: 1.4;">
            <strong>Grace Period & Dashboard Control:</strong> You can cancel this action at any time from the CloudOptimizer dashboard during the countdown.
          </p>
        </div>
      </body>
    </html>
    """

    if not smtp_host:
        logger.info(f"Simulated email delivery to {recipient} (SMTP_HOST not set).")
        return True

    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = sender_email
        msg["To"] = recipient
        msg.attach(MIMEText(html_content, "html"))

        with smtplib.SMTP(smtp_host, smtp_port, timeout=10) as server:
            if smtp_user and smtp_password:
                server.starttls()
                server.login(smtp_user, smtp_password)
            server.sendmail(sender_email, [recipient], msg.as_string())

        logger.info(f"Scheduled optimization email successfully dispatched to {recipient}.")
        return True
    except Exception as e:
        logger.error(f"Failed to dispatch email to {recipient}: {e}")
        return False
