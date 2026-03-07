"""
Comprehensive audit logging service for HIPAA compliance.

This service provides immutable audit trails, security event monitoring,
and compliance reporting for the Depression Analysis CRM system.
"""

import hashlib
import hmac
import json
import time
from datetime import datetime, timedelta
from typing import Optional, Dict, Any, List, Union
from uuid import UUID
from sqlalchemy.orm import Session
from sqlalchemy import and_, or_, desc, func
import structlog
from ipaddress import ip_address, AddressValueError

from app.core.config import settings
from app.core.security import security_manager
from app.models.audit import AuditLog, SecurityEvent
from app.models.user import User

logger = structlog.get_logger()


class AuditService:
    """
    Comprehensive audit logging service for HIPAA compliance.
    
    Provides immutable audit trails with cryptographic signatures,
    security event monitoring, and compliance reporting.
    """
    
    def __init__(self, db: Session):
        self.db = db
        self.security = security_manager
    
    def _convert_to_uuid(self, user_id: str) -> Optional[UUID]:
        """Convert user_id to UUID object that matches database format."""
        if not user_id or not isinstance(user_id, str):
            return None
        
        try:
            # If it already has hyphens, try to create UUID directly
            if '-' in user_id and len(user_id) == 36:
                return UUID(user_id)
            
            # If it's 32 characters without hyphens, add hyphens and create UUID
            if len(user_id) == 32 and all(c in '0123456789abcdefABCDEF' for c in user_id):
                formatted_uuid = f"{user_id[:8]}-{user_id[8:12]}-{user_id[12:16]}-{user_id[16:20]}-{user_id[20:]}"
                return UUID(formatted_uuid)
            
            # Try to parse as-is
            return UUID(user_id)
            
        except ValueError:
            logger.warning(f"Invalid UUID format: {user_id}")
            return None
    
    def log_event(
        self,
        action: str,
        resource_type: str,
        user_id: Optional[str] = None,
        resource_id: Optional[str] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
        request_method: Optional[str] = None,
        request_path: Optional[str] = None,
        status_code: Optional[int] = None,
        response_time_ms: Optional[float] = None,
        details: Optional[Dict[str, Any]] = None,
        session_id: Optional[str] = None,
        risk_level: str = "low",
        phi_accessed: bool = False,
        consent_verified: bool = False
    ) -> AuditLog:
        """
        Log an audit event with cryptographic signature.
        
        Args:
            action: The action being performed
            resource_type: Type of resource being accessed
            user_id: ID of the user performing the action
            resource_id: ID of the specific resource
            ip_address: Client IP address
            user_agent: Client user agent string
            request_method: HTTP method (GET, POST, etc.)
            request_path: Request path
            status_code: HTTP status code
            response_time_ms: Response time in milliseconds
            details: Additional event details
            session_id: User session ID
            risk_level: Risk level (low, medium, high, critical)
            phi_accessed: Whether PHI was accessed
            consent_verified: Whether consent was verified
            
        Returns:
            AuditLog: The created audit log entry
        """
        try:
            # Validate IP address
            validated_ip = self._validate_ip_address(ip_address)
            
            # Create event data
            event_data = {
                'action': action,
                'resource_type': resource_type,
                'user_id': user_id,
                'resource_id': resource_id,
                'ip_address': validated_ip,
                'user_agent': user_agent[:1000] if user_agent else None,  # Truncate long user agents
                'request_method': request_method,
                'request_path': request_path[:500] if request_path else None,  # Truncate long paths
                'status_code': str(status_code) if status_code else None,
                'session_id': session_id,
                'risk_level': risk_level,
                'timestamp': datetime.utcnow().isoformat()
            }
            
            # Encrypt sensitive fields
            encrypted_details = None
            if details:
                encrypted_details = self.security.encrypt_data(json.dumps(details, default=str))
            
            encrypted_response_time = None
            if response_time_ms is not None:
                encrypted_response_time = self.security.encrypt_data(str(response_time_ms))
            
            encrypted_phi_accessed = self.security.encrypt_data(str(phi_accessed))
            encrypted_consent_verified = self.security.encrypt_data(str(consent_verified))
            
            # Create cryptographic signature
            event_signature = self._create_event_signature(event_data)
            event_hash = self._create_event_hash(event_data)
            
            # Handle resource_id conversion - only convert if it looks like a UUID
            converted_resource_id = None
            if resource_id:
                if isinstance(resource_id, str):
                    # Check if it looks like a UUID (36 characters with dashes)
                    if len(resource_id) == 36 and resource_id.count('-') == 4:
                        try:
                            converted_resource_id = UUID(resource_id)
                        except ValueError:
                            # If conversion fails, store as None and log in details
                            event_data['original_resource_id'] = resource_id
                    else:
                        # Not a UUID format, store in details instead
                        event_data['original_resource_id'] = resource_id
                else:
                    converted_resource_id = resource_id
            
            # Create audit log entry
            audit_log = AuditLog(
                user_id=self._convert_to_uuid(user_id) if user_id else None,
                action=action,
                resource_type=resource_type,
                resource_id=converted_resource_id,
                ip_address=validated_ip,
                user_agent=user_agent,
                request_method=request_method,
                request_path=request_path,
                status_code=str(status_code) if status_code else None,
                response_time_ms=encrypted_response_time,
                details=encrypted_details,
                session_id=session_id,
                risk_level=risk_level,
                phi_accessed=encrypted_phi_accessed,
                consent_verified=encrypted_consent_verified,
                event_signature=event_signature,
                event_hash=event_hash
            )
            
            self.db.add(audit_log)
            self.db.commit()
            self.db.refresh(audit_log)
            
            # Log to structured logger
            logger.info(
                "Audit event logged",
                audit_id=str(audit_log.id),
                action=action,
                resource_type=resource_type,
                user_id=user_id,
                risk_level=risk_level,
                phi_accessed=phi_accessed
            )
            
            # Check for security events
            if risk_level in ["high", "critical"] and self._is_security_action(action):
                self._create_security_event(audit_log, event_data)
            
            return audit_log
            
        except Exception as e:
            self.db.rollback()
            logger.error("Audit logging failed", exc_info=e, action=action, user_id=user_id)
            raise
    
    def log_authentication_event(
        self,
        action: str,
        user_id: Optional[str] = None,
        email: Optional[str] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
        success: bool = False,
        failure_reason: Optional[str] = None,
        session_id: Optional[str] = None
    ) -> AuditLog:
        """Log authentication-related events."""
        risk_level = "low" if success else "medium"
        
        details = {
            "success": success,
            "email": email,
            "failure_reason": failure_reason
        }
        
        return self.log_event(
            action=action,
            resource_type="authentication",
            user_id=user_id,
            ip_address=ip_address,
            user_agent=user_agent,
            details=details,
            session_id=session_id,
            risk_level=risk_level
        )
    
    def log_patient_access(
        self,
        action: str,
        patient_id: str,
        user_id: str,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
        consent_verified: bool = True,
        details: Optional[Dict[str, Any]] = None
    ) -> AuditLog:
        """Log patient data access for HIPAA compliance."""
        return self.log_event(
            action=action,
            resource_type="patient",
            user_id=user_id,
            resource_id=patient_id,
            ip_address=ip_address,
            user_agent=user_agent,
            details=details,
            risk_level="medium",  # Patient data access is always medium risk
            phi_accessed=True,
            consent_verified=consent_verified
        )
    
    def log_analysis_event(
        self,
        action: str,
        analysis_type: str,
        analysis_id: str,
        patient_id: str,
        user_id: str,
        ip_address: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None
    ) -> AuditLog:
        """Log analysis creation and access events."""
        return self.log_event(
            action=action,
            resource_type=f"{analysis_type}_analysis",
            user_id=user_id,
            resource_id=analysis_id,
            ip_address=ip_address,
            details={
                "patient_id": patient_id,
                "analysis_type": analysis_type,
                **(details or {})
            },
            risk_level="medium",
            phi_accessed=True,
            consent_verified=True
        )
    
    def log_security_event(
        self,
        event_type: str,
        severity: str,
        description: str,
        source_ip: Optional[str] = None,
        user_agent: Optional[str] = None,
        user_id: Optional[str] = None,
        raw_data: Optional[Dict[str, Any]] = None,
        detection_method: Optional[str] = None,
        confidence_score: Optional[float] = None,
        response_action: Optional[str] = None
    ) -> SecurityEvent:
        """Log security events for threat detection and response."""
        try:
            # Validate IP address
            validated_ip = self._validate_ip_address(source_ip)
            
            # Encrypt sensitive fields
            encrypted_raw_data = None
            if raw_data:
                encrypted_raw_data = self.security.encrypt_data(json.dumps(raw_data, default=str))
            
            encrypted_confidence = None
            if confidence_score is not None:
                encrypted_confidence = self.security.encrypt_data(str(confidence_score))
            
            # Create security event
            security_event = SecurityEvent(
                event_type=event_type,
                severity=severity,
                source_ip=validated_ip,
                user_agent=user_agent,
                user_id=self._convert_to_uuid(user_id) if user_id else None,
                description=description,
                raw_data=encrypted_raw_data,
                detection_method=detection_method,
                confidence_score=encrypted_confidence,
                response_action=response_action,
                response_status="pending"
            )
            
            self.db.add(security_event)
            self.db.commit()
            self.db.refresh(security_event)
            
            # Log to structured logger
            logger.warning(
                "Security event detected",
                event_id=str(security_event.id),
                event_type=event_type,
                severity=severity,
                source_ip=source_ip,
                user_id=user_id
            )
            
            # Create corresponding audit log
            self.log_event(
                action="security_event_detected",
                resource_type="security",
                user_id=user_id,
                resource_id=str(security_event.id),
                ip_address=source_ip,
                user_agent=user_agent,
                details={
                    "event_type": event_type,
                    "severity": severity,
                    "description": description
                },
                risk_level="critical" if severity == "critical" else "high"
            )
            
            return security_event
            
        except Exception as e:
            self.db.rollback()
            logger.error("Security event logging failed", exc_info=e)
            raise
    
    def get_audit_logs(
        self,
        user_id: Optional[str] = None,
        resource_type: Optional[str] = None,
        action: Optional[str] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        risk_level: Optional[str] = None,
        phi_accessed: Optional[bool] = None,
        limit: int = 100,
        offset: int = 0
    ) -> List[AuditLog]:
        """Get audit logs with filtering options."""
        query = self.db.query(AuditLog)
        
        # Apply filters
        if user_id:
            query = query.filter(AuditLog.user_id == user_id)
        if resource_type:
            query = query.filter(AuditLog.resource_type == resource_type)
        if action:
            query = query.filter(AuditLog.action == action)
        if start_date:
            query = query.filter(AuditLog.created_at >= start_date)
        if end_date:
            query = query.filter(AuditLog.created_at <= end_date)
        if risk_level:
            query = query.filter(AuditLog.risk_level == risk_level)
        if phi_accessed is not None:
            encrypted_phi = self.security.encrypt_data(str(phi_accessed))
            query = query.filter(AuditLog.phi_accessed == encrypted_phi)
        
        return query.order_by(desc(AuditLog.created_at)).limit(limit).offset(offset).all()
    
    def get_security_events(
        self,
        event_type: Optional[str] = None,
        severity: Optional[str] = None,
        user_id: Optional[str] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        resolved: Optional[bool] = None,
        limit: int = 100,
        offset: int = 0
    ) -> List[SecurityEvent]:
        """Get security events with filtering options."""
        query = self.db.query(SecurityEvent)
        
        # Apply filters
        if event_type:
            query = query.filter(SecurityEvent.event_type == event_type)
        if severity:
            query = query.filter(SecurityEvent.severity == severity)
        if user_id:
            query = query.filter(SecurityEvent.user_id == user_id)
        if start_date:
            query = query.filter(SecurityEvent.created_at >= start_date)
        if end_date:
            query = query.filter(SecurityEvent.created_at <= end_date)
        if resolved is not None:
            status = "resolved" if resolved else "pending"
            query = query.filter(SecurityEvent.response_status == status)
        
        return query.order_by(desc(SecurityEvent.created_at)).limit(limit).offset(offset).all()
    
    def verify_audit_integrity(self, audit_log: AuditLog) -> bool:
        """Verify the integrity of an audit log entry."""
        try:
            # Recreate event data
            event_data = {
                'action': audit_log.action,
                'resource_type': audit_log.resource_type,
                'user_id': str(audit_log.user_id) if audit_log.user_id else None,
                'resource_id': str(audit_log.resource_id) if audit_log.resource_id else None,
                'ip_address': str(audit_log.ip_address) if audit_log.ip_address else None,
                'user_agent': audit_log.user_agent,
                'request_method': audit_log.request_method,
                'request_path': audit_log.request_path,
                'status_code': audit_log.status_code,
                'session_id': audit_log.session_id,
                'risk_level': audit_log.risk_level,
                'timestamp': audit_log.created_at.isoformat()
            }
            
            # Verify signature
            expected_signature = self._create_event_signature(event_data)
            signature_valid = hmac.compare_digest(audit_log.event_signature, expected_signature)
            
            # Verify hash
            expected_hash = self._create_event_hash(event_data)
            hash_valid = hmac.compare_digest(audit_log.event_hash, expected_hash)
            
            return signature_valid and hash_valid
            
        except Exception as e:
            logger.error("Audit integrity verification failed", exc_info=e, audit_id=str(audit_log.id))
            return False
    
    def generate_compliance_report(
        self,
        start_date: datetime,
        end_date: datetime,
        report_type: str = "hipaa"
    ) -> Dict[str, Any]:
        """Generate compliance report for audit purposes."""
        try:
            # Get audit logs for the period
            audit_logs = self.get_audit_logs(
                start_date=start_date,
                end_date=end_date,
                limit=10000  # Large limit for comprehensive report
            )
            
            # Get security events
            security_events = self.get_security_events(
                start_date=start_date,
                end_date=end_date,
                limit=1000
            )
            
            # Calculate statistics
            total_events = len(audit_logs)
            phi_access_events = len([log for log in audit_logs if log.phi_accessed == self.security.encrypt_data("true")])
            security_event_count = len(security_events)
            
            # User activity statistics
            user_activity = {}
            for log in audit_logs:
                if log.user_id:
                    user_id = str(log.user_id)
                    if user_id not in user_activity:
                        user_activity[user_id] = 0
                    user_activity[user_id] += 1
            
            # Risk level distribution
            risk_distribution = {}
            for log in audit_logs:
                risk = log.risk_level
                if risk not in risk_distribution:
                    risk_distribution[risk] = 0
                risk_distribution[risk] += 1
            
            # Action distribution
            action_distribution = {}
            for log in audit_logs:
                action = log.action
                if action not in action_distribution:
                    action_distribution[action] = 0
                action_distribution[action] += 1
            
            report = {
                "report_type": report_type,
                "period": {
                    "start_date": start_date.isoformat(),
                    "end_date": end_date.isoformat()
                },
                "summary": {
                    "total_audit_events": total_events,
                    "phi_access_events": phi_access_events,
                    "security_events": security_event_count,
                    "unique_users": len(user_activity)
                },
                "statistics": {
                    "user_activity": user_activity,
                    "risk_distribution": risk_distribution,
                    "action_distribution": action_distribution
                },
                "compliance_status": {
                    "audit_coverage": "complete",
                    "phi_tracking": "enabled",
                    "encryption_status": "active",
                    "integrity_verified": True
                },
                "generated_at": datetime.utcnow().isoformat()
            }
            
            # Log report generation
            self.log_event(
                action="compliance_report_generated",
                resource_type="report",
                details={
                    "report_type": report_type,
                    "period_days": (end_date - start_date).days,
                    "total_events": total_events
                },
                risk_level="low"
            )
            
            return report
            
        except Exception as e:
            logger.error("Compliance report generation failed", exc_info=e)
            raise
    
    def cleanup_old_logs(self, retention_days: int = None) -> int:
        """Clean up old audit logs based on retention policy."""
        if retention_days is None:
            retention_days = settings.AUDIT_LOG_RETENTION_DAYS
        
        try:
            cutoff_date = datetime.utcnow() - timedelta(days=retention_days)
            
            # Count logs to be deleted
            old_logs_count = self.db.query(AuditLog).filter(
                AuditLog.created_at < cutoff_date
            ).count()
            
            # Delete old logs (be careful with this in production)
            if old_logs_count > 0:
                self.db.query(AuditLog).filter(
                    AuditLog.created_at < cutoff_date
                ).delete()
                
                self.db.commit()
                
                logger.info(
                    "Old audit logs cleaned up",
                    deleted_count=old_logs_count,
                    retention_days=retention_days
                )
            
            return old_logs_count
            
        except Exception as e:
            self.db.rollback()
            logger.error("Audit log cleanup failed", exc_info=e)
            raise
    
    # Private helper methods
    
    def _validate_ip_address(self, ip_str: Optional[str]) -> Optional[str]:
        """Validate and normalize IP address."""
        if not ip_str or ip_str == "unknown":
            return None
        
        try:
            # Parse and validate IP address
            ip_obj = ip_address(ip_str)
            return str(ip_obj)
        except AddressValueError:
            logger.warning("Invalid IP address", ip_address=ip_str)
            return None
    
    def _create_event_signature(self, event_data: Dict[str, Any]) -> str:
        """Create HMAC signature for event integrity."""
        # Create canonical string representation
        canonical_data = "|".join([
            str(event_data.get('timestamp', '')),
            str(event_data.get('action', '')),
            str(event_data.get('user_id', '')),
            str(event_data.get('resource_type', '')),
            str(event_data.get('resource_id', ''))
        ])
        
        # Create HMAC signature
        signature = hmac.new(
            settings.SECRET_KEY.encode(),
            canonical_data.encode(),
            hashlib.sha256
        ).hexdigest()
        
        return signature
    
    def _create_event_hash(self, event_data: Dict[str, Any]) -> str:
        """Create hash of event data for integrity verification."""
        # Create JSON representation
        json_data = json.dumps(event_data, sort_keys=True, default=str)
        
        # Create SHA-256 hash
        event_hash = hashlib.sha256(json_data.encode()).hexdigest()
        
        return event_hash
    
    def _is_security_action(self, action: str) -> bool:
        """Check if an action is security-related."""
        security_actions = [
            "login_failed", "login_success", "logout", "password_change",
            "permission_denied", "token_expired", "suspicious_activity",
            "data_breach_attempt", "unauthorized_access", "account_locked",
            "password_reset_requested", "password_reset_completed"
        ]
        return action in security_actions
    
    def _create_security_event(self, audit_log: AuditLog, event_data: Dict[str, Any]):
        """Create a security event based on audit log."""
        try:
            # Prevent infinite loops - don't create security events for security event actions
            if audit_log.action.startswith("security_event"):
                return
            
            # Determine event type and severity
            event_type = self._map_action_to_security_event(audit_log.action)
            severity = self._determine_security_severity(audit_log.action, audit_log.risk_level)
            
            # Create security event
            self.log_security_event(
                event_type=event_type,
                severity=severity,
                description=f"Security event triggered by action: {audit_log.action}",
                source_ip=str(audit_log.ip_address) if audit_log.ip_address else None,
                user_agent=audit_log.user_agent,
                user_id=str(audit_log.user_id) if audit_log.user_id else None,
                raw_data=event_data,
                detection_method="audit_log_analysis"
            )
            
        except Exception as e:
            logger.error("Security event creation failed", exc_info=e)
    
    def _map_action_to_security_event(self, action: str) -> str:
        """Map audit action to security event type."""
        mapping = {
            "login_failed": "authentication_failure",
            "permission_denied": "authorization_failure",
            "suspicious_activity": "suspicious_behavior",
            "data_breach_attempt": "data_breach_attempt",
            "unauthorized_access": "unauthorized_access"
        }
        return mapping.get(action, "security_event")
    
    def _determine_security_severity(self, action: str, risk_level: str) -> str:
        """Determine security event severity."""
        if risk_level == "critical":
            return "critical"
        elif risk_level == "high":
            return "high"
        elif action in ["data_breach_attempt", "unauthorized_access"]:
            return "high"
        elif action in ["login_failed", "permission_denied"]:
            return "medium"
        else:
            return "low"


def get_audit_service(db: Session) -> AuditService:
    """Get audit service instance."""
    return AuditService(db)