"""Pydantic models for Grafana webhook data."""
from typing import Dict, List, Optional, Any, Union
from datetime import datetime
from pydantic import BaseModel, Field


class GrafanaAlert(BaseModel):
    """Individual alert from Grafana webhook."""
    status: str  # "firing" or "resolved"
    labels: Dict[str, str] = Field(default_factory=dict)
    annotations: Dict[str, str] = Field(default_factory=dict)
    startsAt: Optional[str] = None
    endsAt: Optional[str] = None
    values: Optional[Dict[str, Union[str, int, float]]] = None
    generatorURL: Optional[str] = None
    fingerprint: Optional[str] = None
    silenceURL: Optional[str] = None
    dashboardURL: Optional[str] = None
    panelURL: Optional[str] = None
    imageURL: Optional[str] = None


class GrafanaWebhookPayload(BaseModel):
    """Standard Grafana webhook payload."""
    receiver: Optional[str] = None
    status: str  # "firing" or "resolved" (group status)
    orgId: Optional[int] = None
    alerts: List[GrafanaAlert] = Field(default_factory=list)
    groupLabels: Dict[str, str] = Field(default_factory=dict)
    commonLabels: Dict[str, str] = Field(default_factory=dict)
    commonAnnotations: Dict[str, str] = Field(default_factory=dict)
    externalURL: Optional[str] = None
    version: Optional[str] = None
    groupKey: Optional[str] = None
    truncatedAlerts: Optional[int] = None
    state: Optional[str] = None  # "alerting" or "ok"
    title: Optional[str] = None
    message: Optional[str] = None


class CustomAlert(BaseModel):
    """Custom alert format (simplified)."""
    ip: str
    hostname: str
    resource: str
    value: str = ""
    severity_code: int
    status: str  # "firing" or "resolved"


class CustomWebhookPayload(BaseModel):
    """Custom webhook payload format."""
    alerts: List[CustomAlert]


class MappedAlert(BaseModel):
    """Alert data mapped for scetm execution."""
    ip: str
    hostname: str
    resource: str
    value: str
    severity_code: int  # 1=normal, 2=warning, 3=critical, 4=fatal
    status: str
    
    @property
    def scetm_data(self) -> str:
        """Generate scetm -d parameter format."""
        return f"{self.ip}::{self.hostname}::{self.resource}::{self.value}::{self.severity_code}"
    
    @property
    def dedup_key(self) -> str:
        """Generate deduplication key."""
        return f"{self.ip}|{self.hostname}|{self.resource}|{self.status}"


class WebhookResponse(BaseModel):
    """Webhook response model."""
    ok: bool
    executed: int = 0
    message: str = "Success"


class ErrorResponse(BaseModel):
    """Error response model."""
    ok: bool = False
    code: str
    message: str
    detail: Optional[str] = None


class ExecutionResult(BaseModel):
    """Result of scetm command execution."""
    success: bool
    exit_code: int
    stdout: str = ""
    stderr: str = ""
    duration_ms: float
    command: List[str]
    alert_key: str


class HealthResponse(BaseModel):
    """Health check response."""
    status: str = "healthy"
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    version: str = "0.1.0"


class MetricsData(BaseModel):
    """Metrics data structure."""
    total_requests: int = 0
    successful_executions: int = 0
    failed_executions: int = 0
    duplicate_requests: int = 0
    avg_execution_time_ms: float = 0.0
    uptime_seconds: float = 0.0 