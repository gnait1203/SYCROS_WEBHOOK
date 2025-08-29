"""Grafana webhook payload parsing logic."""
import re
import socket
from typing import List, Dict, Any, Optional, Union
from urllib.parse import urlparse

from .models import (
    GrafanaWebhookPayload, 
    CustomWebhookPayload,
    GrafanaAlert,
    CustomAlert,
    MappedAlert
)
from .config import settings


class PayloadParser:
    """Parser for Grafana webhook payloads."""
    
    @staticmethod
    def parse_payload(raw_payload: Dict[str, Any]) -> Union[GrafanaWebhookPayload, CustomWebhookPayload]:
        """Parse raw JSON payload into appropriate model."""
        # Try to detect custom payload format first
        if "alerts" in raw_payload:
            alerts = raw_payload.get("alerts", [])
            if alerts and isinstance(alerts[0], dict):
                # Check if it's a custom format (has direct ip, hostname, etc.)
                first_alert = alerts[0]
                if all(key in first_alert for key in ["ip", "hostname", "resource", "severity_code"]):
                    return CustomWebhookPayload(**raw_payload)
        
        # Default to standard Grafana format
        return GrafanaWebhookPayload(**raw_payload)
    
    @staticmethod
    def map_alerts(payload: Union[GrafanaWebhookPayload, CustomWebhookPayload]) -> List[MappedAlert]:
        """Map webhook payload to MappedAlert objects."""
        mapped_alerts = []
        
        if isinstance(payload, CustomWebhookPayload):
            # Custom payload - direct mapping
            for alert in payload.alerts:
                mapped_alerts.append(MappedAlert(
                    ip=alert.ip,
                    hostname=alert.hostname,
                    resource=alert.resource,
                    value=alert.value,
                    severity_code=alert.severity_code if alert.status != "resolved" else 1,
                    status=alert.status
                ))
        else:
            # Standard Grafana payload - extract and map fields
            for alert in payload.alerts:
                mapped_alert = PayloadParser._map_standard_alert(alert, payload)
                if mapped_alert:
                    mapped_alerts.append(mapped_alert)
        
        return mapped_alerts
    
    @staticmethod
    def _map_standard_alert(alert: GrafanaAlert, payload: GrafanaWebhookPayload) -> Optional[MappedAlert]:
        """Map standard Grafana alert to MappedAlert."""
        # Extract IP
        ip = PayloadParser._extract_ip(alert, payload)
        if not ip:
            return None
        
        # Extract hostname
        hostname = PayloadParser._extract_hostname(alert, payload, ip)
        if not hostname:
            return None
        
        # Extract resource name
        resource = PayloadParser._extract_resource(alert, payload)
        if not resource:
            return None
        
        # Extract value
        value = PayloadParser._extract_value(alert, payload)
        
        # Extract severity code
        severity_code = PayloadParser._extract_severity_code(alert, payload)
        
        return MappedAlert(
            ip=ip,
            hostname=hostname,
            resource=resource,
            value=value,
            severity_code=severity_code,
            status=alert.status
        )
    
    @staticmethod
    def _extract_ip(alert: GrafanaAlert, payload: GrafanaWebhookPayload) -> Optional[str]:
        """Extract IP address from alert."""
        # Priority 1: alert.labels.ip
        if "ip" in alert.labels:
            return alert.labels["ip"]
        
        # Priority 2: extract from alert.labels.instance (host:port format)
        if "instance" in alert.labels:
            instance = alert.labels["instance"]
            # Parse host:port format
            if ":" in instance:
                host = instance.split(":")[0]
                # Validate if it's an IP address
                if PayloadParser._is_valid_ip(host):
                    return host
                # If it's a hostname, resolve to IP if needed
                return host  # Return hostname as-is for now
            else:
                return instance
        
        # Priority 3: commonLabels.ip
        if "ip" in payload.commonLabels:
            return payload.commonLabels["ip"]
        
        return None
    
    @staticmethod
    def _extract_hostname(alert: GrafanaAlert, payload: GrafanaWebhookPayload, ip: str) -> Optional[str]:
        """Extract hostname from alert."""
        # Priority 1: alert.labels.hostname
        if "hostname" in alert.labels:
            return alert.labels["hostname"]
        
        # Priority 2: extract from alert.labels.instance
        if "instance" in alert.labels:
            instance = alert.labels["instance"]
            if ":" in instance:
                host = instance.split(":")[0]
                return host
            else:
                return instance
        
        # Priority 3: reverse DNS lookup (if enabled)
        if settings.REVERSE_DNS:
            try:
                hostname = socket.gethostbyaddr(ip)[0]
                return hostname
            except (socket.herror, socket.gaierror):
                pass  # Fallback to IP
        
        # Fallback: use IP as hostname
        return ip
    
    @staticmethod
    def _extract_resource(alert: GrafanaAlert, payload: GrafanaWebhookPayload) -> Optional[str]:
        """Extract resource name from alert."""
        # Priority 1: alert.labels.alertname
        if "alertname" in alert.labels:
            return alert.labels["alertname"]
        
        # Priority 2: alert.annotations.summary
        if "summary" in alert.annotations:
            return alert.annotations["summary"]
        
        # Priority 3: commonLabels.alertname
        if "alertname" in payload.commonLabels:
            return payload.commonLabels["alertname"]
        
        return None
    
    @staticmethod
    def _extract_value(alert: GrafanaAlert, payload: GrafanaWebhookPayload) -> str:
        """Extract value from alert."""
        # Priority 1: alert.values using configured path
        if alert.values:
            # Simple implementation - look for common value keys
            for key in ["B", "Value", "value", "val"]:
                if key in alert.values:
                    return str(alert.values[key])
        
        # Priority 2: alert.annotations.value
        if "value" in alert.annotations:
            return alert.annotations["value"]
        
        # Fallback: empty string
        return ""
    
    @staticmethod
    def _extract_severity_code(alert: GrafanaAlert, payload: GrafanaWebhookPayload) -> int:
        """Extract severity code from alert."""
        # If alert is resolved, always return 1 (normal)
        if alert.status == "resolved":
            return 1
        
        # Check severity label
        severity_map = settings.severity_map
        severity_label = alert.labels.get("severity", "").lower()
        
        if severity_label in severity_map:
            return severity_map[severity_label]
        
        # Check common labels
        common_severity = payload.commonLabels.get("severity", "").lower()
        if common_severity in severity_map:
            return severity_map[common_severity]
        
        # Default severity for firing alerts
        return 3  # critical
    
    @staticmethod
    def _is_valid_ip(ip_str: str) -> bool:
        """Check if string is a valid IP address."""
        try:
            socket.inet_aton(ip_str)
            return True
        except socket.error:
            return False 