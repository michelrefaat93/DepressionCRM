"""
Security Alert Service for Depression Analysis CRM.

This service provides comprehensive security event alerting and notifications
for real-time security monitoring, threat detection, and compliance reporting.
"""

import json
import smtplib
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any, Tuple
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from enum import Enum
import structlog
from sqlalchemy.orm import Session

from app.core.config import settings
from app.services.audit_service import get_audit_service

logger = structlog.get_logger()


class AlertSeverity(str, Enum):
    """Alert severity levels."""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class AlertType(str, Enum):
    """Types of security alerts."""
    FAILED_LOGIN = "failed_login"
    ACCOUNT_LOCKED = "account_locked"
    SUSPICIOUS_ACTIVITY = "suspicious_activity"
    SESSION_HIJACK = "session_hijack"
    RATE_LIMIT_EXCEEDED = "rate_limit_exceeded"
    MULTIPLE_SESSIONS = "multiple_sessions"
    DATA_BREACH_ATTEMPT = "data_breach_attempt"
    UNAUTHORIZED_ACCESS = "unauthorized_access"
    SYSTEM_COMPROMISE = "system_compromise"


class SecurityAlertService:
    """
    Comprehensive security alert and notification service.
    
    Provides real-time security event monitoring, threat detection,
    and automated response capabilities for clinical compliance.
    """
    
    def __init__(self, db: Session):
        self.db = db
        self.audit = get_audit_service(db)
        
        # Alert thresholds and configuration
        self.alert_thresholds = {
            AlertType.FAILED_LOGIN: {
                "count": 3,
                "window_minutes": 5,
                "severity": AlertSeverity.MEDIUM
            },
            AlertType.ACCOUNT_LOCKED: {
                "count": 1,
                "window_minutes": 1,
                "severity": AlertSeverity.HIGH
            },
            AlertType.SUSPICIOUS_ACTIVITY: {
                "count": 2,
                "window_minutes": 10,
                "severity": AlertSeverity.HIGH
            },
            AlertType.SESSION_HIJACK: {
                "count": 1,
                "window_minutes": 1,
                "severity": AlertSeverity.CRITICAL
            },
            AlertType.RATE_LIMIT_EXCEEDED: {
                "count": 5,
                "window_minutes": 15,
                "severity": AlertSeverity.MEDIUM
            }
        }
        
        # In-memory alert tracking (in production, use Redis)
        self.alert_history: List[Dict[str, Any]] = []
        
        # Email configuration
        self.smtp_configured = all([
            settings.SMTP_HOST,
            settings.SMTP_USERNAME,
            settings.SMTP_PASSWORD
        ])
        
        logger.info("Security alert service initialized", smtp_configured=self.smtp_configured)
    
    def trigger_security_alert(
        self,
        alert_type: AlertType,
        severity: AlertSeverity,
        user_id: Optional[str] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
        auto_respond: bool = True
    ) -> Dict[str, Any]:
        """
        Trigger a security alert with automated response capabilities.
        
        Args:
            alert_type: Type of security alert
            severity: Alert severity level
            user_id: User ID if applicable
            ip_address: Source IP address
            user_agent: User agent string
            details: Additional alert details
            auto_respond: Whether to trigger automated responses
            
        Returns:
            Dict[str, Any]: Alert information and response actions taken
        """
        try:
            alert_id = f"alert_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}_{alert_type.value}"
            
            alert_data = {
                "alert_id": alert_id,
                "alert_type": alert_type.value,
                "severity": severity.value,
                "timestamp": datetime.utcnow().isoformat(),
                "user_id": user_id,
                "ip_address": ip_address,
                "user_agent": user_agent,
                "details": details or {},
                "auto_respond": auto_respond,
                "actions_taken": []
            }
            
            # Check if this alert should be escalated based on frequency
            should_escalate = self._check_alert_frequency(alert_type, ip_address, user_id)
            if should_escalate:
                alert_data["severity"] = AlertSeverity.CRITICAL.value
                alert_data["escalated"] = True
            
            # Store alert
            self.alert_history.append(alert_data)
            
            # Log security alert
            self.audit.log_event(
                action=f"security_alert_{alert_type.value}",
                resource_type="security_alert",
                user_id=user_id,
                resource_id=alert_id,
                ip_address=ip_address,
                user_agent=user_agent,
                details=alert_data,
                risk_level=severity.value
            )
            
            # Automated responses
            if auto_respond:
                response_actions = self._execute_automated_response(alert_data)
                alert_data["actions_taken"] = response_actions
            
            # Send notifications
            self._send_alert_notifications(alert_data)
            
            logger.warning(
                "Security alert triggered",
                alert_id=alert_id,
                alert_type=alert_type.value,
                severity=severity.value,
                user_id=user_id,
                ip_address=ip_address,
                escalated=alert_data.get("escalated", False)
            )
            
            return alert_data
            
        except Exception as e:
            logger.error("Security alert trigger failed", exc_info=e, alert_type=alert_type.value)
            return {"error": "Alert trigger failed", "alert_type": alert_type.value}
    
    def _check_alert_frequency(
        self,
        alert_type: AlertType,
        ip_address: Optional[str],
        user_id: Optional[str]
    ) -> bool:
        """Check if alert frequency exceeds thresholds for escalation."""
        try:
            threshold_config = self.alert_thresholds.get(alert_type)
            if not threshold_config:
                return False
            
            window_start = datetime.utcnow() - timedelta(minutes=threshold_config["window_minutes"])
            
            # Count recent alerts of the same type
            recent_alerts = [
                alert for alert in self.alert_history
                if (
                    alert["alert_type"] == alert_type.value and
                    datetime.fromisoformat(alert["timestamp"]) > window_start and
                    (not ip_address or alert.get("ip_address") == ip_address) and
                    (not user_id or alert.get("user_id") == user_id)
                )
            ]
            
            return len(recent_alerts) >= threshold_config["count"]
            
        except Exception as e:
            logger.error("Alert frequency check failed", exc_info=e)
            return False
    
    def _execute_automated_response(self, alert_data: Dict[str, Any]) -> List[str]:
        """Execute automated security responses based on alert type and severity."""
        actions_taken = []
        alert_type = AlertType(alert_data["alert_type"])
        severity = AlertSeverity(alert_data["severity"])
        
        try:
            # Critical severity responses
            if severity == AlertSeverity.CRITICAL:
                actions_taken.extend(self._handle_critical_alert(alert_data))
            
            # Alert-specific responses
            if alert_type == AlertType.SESSION_HIJACK:
                actions_taken.extend(self._handle_session_hijack(alert_data))
            elif alert_type == AlertType.SUSPICIOUS_ACTIVITY:
                actions_taken.extend(self._handle_suspicious_activity(alert_data))
            elif alert_type == AlertType.RATE_LIMIT_EXCEEDED:
                actions_taken.extend(self._handle_rate_limit_exceeded(alert_data))
            elif alert_type == AlertType.ACCOUNT_LOCKED:
                actions_taken.extend(self._handle_account_locked(alert_data))
            
            return actions_taken
            
        except Exception as e:
            logger.error("Automated response execution failed", exc_info=e)
            return ["automated_response_failed"]
    
    def _handle_critical_alert(self, alert_data: Dict[str, Any]) -> List[str]:
        """Handle critical security alerts with immediate responses."""
        actions = []
        
        # Log critical event
        self.audit.log_event(
            action="critical_security_alert",
            resource_type="security_response",
            user_id=alert_data.get("user_id"),
            ip_address=alert_data.get("ip_address"),
            details={
                "alert_id": alert_data["alert_id"],
                "original_alert": alert_data["alert_type"],
                "response_level": "critical"
            },
            risk_level="critical"
        )
        
        actions.append("critical_alert_logged")
        
        # In production, this would:
        # - Notify security team immediately
        # - Potentially block IP addresses
        # - Escalate to incident response team
        # - Trigger additional monitoring
        
        return actions
    
    def _handle_session_hijack(self, alert_data: Dict[str, Any]) -> List[str]:
        """Handle potential session hijacking attempts."""
        actions = []
        user_id = alert_data.get("user_id")
        
        if user_id:
            # In production, this would revoke all user sessions
            # For now, just log the action
            self.audit.log_event(
                action="session_hijack_response",
                resource_type="security_response",
                user_id=user_id,
                details={
                    "alert_id": alert_data["alert_id"],
                    "action": "sessions_would_be_revoked"
                },
                risk_level="high"
            )
            actions.append("user_sessions_flagged_for_revocation")
        
        return actions
    
    def _handle_suspicious_activity(self, alert_data: Dict[str, Any]) -> List[str]:
        """Handle suspicious activity detection."""
        actions = []
        ip_address = alert_data.get("ip_address")
        
        if ip_address:
            # Log suspicious IP for monitoring
            self.audit.log_event(
                action="suspicious_ip_flagged",
                resource_type="security_response",
                ip_address=ip_address,
                details={
                    "alert_id": alert_data["alert_id"],
                    "flagged_for_monitoring": True
                },
                risk_level="medium"
            )
            actions.append("ip_address_flagged_for_monitoring")
        
        return actions
    
    def _handle_rate_limit_exceeded(self, alert_data: Dict[str, Any]) -> List[str]:
        """Handle rate limit violations."""
        actions = []
        
        # Log rate limit violation
        self.audit.log_event(
            action="rate_limit_violation_response",
            resource_type="security_response",
            ip_address=alert_data.get("ip_address"),
            details={
                "alert_id": alert_data["alert_id"],
                "rate_limit_enforced": True
            },
            risk_level="low"
        )
        actions.append("rate_limit_enforced")
        
        return actions
    
    def _handle_account_locked(self, alert_data: Dict[str, Any]) -> List[str]:
        """Handle account lockout events."""
        actions = []
        user_id = alert_data.get("user_id")
        
        if user_id:
            # Log account lockout
            self.audit.log_event(
                action="account_lockout_response",
                resource_type="security_response",
                user_id=user_id,
                details={
                    "alert_id": alert_data["alert_id"],
                    "lockout_confirmed": True
                },
                risk_level="medium"
            )
            actions.append("account_lockout_confirmed")
        
        return actions
    
    def _send_alert_notifications(self, alert_data: Dict[str, Any]):
        """Send alert notifications via configured channels."""
        try:
            severity = AlertSeverity(alert_data["severity"])
            
            # Send email notifications for high and critical alerts
            if severity in [AlertSeverity.HIGH, AlertSeverity.CRITICAL] and self.smtp_configured:
                self._send_email_alert(alert_data)
            
            # Log notification attempt
            self.audit.log_event(
                action="alert_notification_sent",
                resource_type="security_notification",
                details={
                    "alert_id": alert_data["alert_id"],
                    "notification_channels": ["email"] if self.smtp_configured else ["log_only"],
                    "severity": severity.value
                },
                risk_level="low"
            )
            
        except Exception as e:
            logger.error("Alert notification failed", exc_info=e, alert_id=alert_data.get("alert_id"))
    
    def _send_email_alert(self, alert_data: Dict[str, Any]):
        """Send email alert notification."""
        try:
            if not self.smtp_configured:
                logger.warning("SMTP not configured, skipping email alert")
                return
            
            # Create email message
            msg = MIMEMultipart()
            msg['From'] = settings.SMTP_USERNAME
            msg['To'] = settings.SMTP_USERNAME  # In production, use security team email
            msg['Subject'] = f"[SECURITY ALERT] {alert_data['alert_type'].upper()} - {alert_data['severity'].upper()}"
            
            # Email body
            body = self._format_alert_email(alert_data)
            msg.attach(MIMEText(body, 'html'))
            
            # Send email
            with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT) as server:
                if settings.SMTP_USE_TLS:
                    server.starttls()
                server.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
                server.send_message(msg)
            
            logger.info("Security alert email sent", alert_id=alert_data["alert_id"])
            
        except Exception as e:
            logger.error("Email alert failed", exc_info=e, alert_id=alert_data.get("alert_id"))
    
    def _format_alert_email(self, alert_data: Dict[str, Any]) -> str:
        """Format security alert email content."""
        return f"""
        <html>
        <body>
            <h2>Security Alert - Depression Analysis CRM</h2>
            
            <table border="1" cellpadding="5" cellspacing="0">
                <tr><td><strong>Alert ID:</strong></td><td>{alert_data['alert_id']}</td></tr>
                <tr><td><strong>Alert Type:</strong></td><td>{alert_data['alert_type']}</td></tr>
                <tr><td><strong>Severity:</strong></td><td>{alert_data['severity']}</td></tr>
                <tr><td><strong>Timestamp:</strong></td><td>{alert_data['timestamp']}</td></tr>
                <tr><td><strong>User ID:</strong></td><td>{alert_data.get('user_id', 'N/A')}</td></tr>
                <tr><td><strong>IP Address:</strong></td><td>{alert_data.get('ip_address', 'N/A')}</td></tr>
                <tr><td><strong>User Agent:</strong></td><td>{alert_data.get('user_agent', 'N/A')}</td></tr>
            </table>
            
            <h3>Details:</h3>
            <pre>{json.dumps(alert_data.get('details', {}), indent=2)}</pre>
            
            <h3>Actions Taken:</h3>
            <ul>
                {''.join(f'<li>{action}</li>' for action in alert_data.get('actions_taken', []))}
            </ul>
            
            <p><em>This is an automated security alert from the Depression Analysis CRM system.</em></p>
        </body>
        </html>
        """
    
    def get_recent_alerts(
        self,
        hours: int = 24,
        severity: Optional[AlertSeverity] = None,
        alert_type: Optional[AlertType] = None
    ) -> List[Dict[str, Any]]:
        """Get recent security alerts with optional filtering."""
        try:
            cutoff_time = datetime.utcnow() - timedelta(hours=hours)
            
            filtered_alerts = []
            for alert in self.alert_history:
                alert_time = datetime.fromisoformat(alert["timestamp"])
                
                # Time filter
                if alert_time < cutoff_time:
                    continue
                
                # Severity filter
                if severity and alert["severity"] != severity.value:
                    continue
                
                # Type filter
                if alert_type and alert["alert_type"] != alert_type.value:
                    continue
                
                filtered_alerts.append(alert)
            
            # Sort by timestamp (most recent first)
            filtered_alerts.sort(key=lambda x: x["timestamp"], reverse=True)
            
            return filtered_alerts
            
        except Exception as e:
            logger.error("Recent alerts retrieval failed", exc_info=e)
            return []
    
    def get_alert_statistics(self, hours: int = 24) -> Dict[str, Any]:
        """Get security alert statistics for the specified time period."""
        try:
            recent_alerts = self.get_recent_alerts(hours)
            
            stats = {
                "total_alerts": len(recent_alerts),
                "by_severity": {},
                "by_type": {},
                "by_hour": {},
                "escalated_alerts": 0,
                "automated_responses": 0
            }
            
            # Initialize counters
            for severity in AlertSeverity:
                stats["by_severity"][severity.value] = 0
            
            for alert_type in AlertType:
                stats["by_type"][alert_type.value] = 0
            
            # Process alerts
            for alert in recent_alerts:
                # Count by severity
                stats["by_severity"][alert["severity"]] += 1
                
                # Count by type
                stats["by_type"][alert["alert_type"]] += 1
                
                # Count escalated alerts
                if alert.get("escalated"):
                    stats["escalated_alerts"] += 1
                
                # Count automated responses
                if alert.get("actions_taken"):
                    stats["automated_responses"] += 1
                
                # Count by hour
                alert_hour = datetime.fromisoformat(alert["timestamp"]).strftime("%Y-%m-%d %H:00")
                stats["by_hour"][alert_hour] = stats["by_hour"].get(alert_hour, 0) + 1
            
            return stats
            
        except Exception as e:
            logger.error("Alert statistics generation failed", exc_info=e)
            return {"error": "Statistics generation failed"}


def get_security_alert_service(db: Session) -> SecurityAlertService:
    """Get security alert service instance."""
    return SecurityAlertService(db)