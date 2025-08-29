"""Configuration management for SYCROS Webhook Adapter."""
import os
import json
from typing import Dict, Any, Optional
from pydantic import validator
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings from environment variables."""
    
    # Server settings
    PORT: int = 8080
    HOST: str = "0.0.0.0"
    
    # HMAC Authentication
    HMAC_ENABLED: bool = False
    HMAC_SECRET: str = ""
    HMAC_HEADER: str = "X-Grafana-Alerting-Signature"
    HMAC_TS_HEADER: Optional[str] = "X-Grafana-Alerting-Timestamp"
    HMAC_MAX_AGE_SECONDS: int = 300  # 5분
    
    # Basic Authentication
    BASIC_USER: Optional[str] = None
    BASIC_PASS: Optional[str] = None
    
    # Authorization Header Authentication
    AUTHZ_SCHEME: Optional[str] = None  # e.g., "Bearer"
    AUTHZ_TOKEN: Optional[str] = None
    
    # SCETM Command Settings
    SCETM_PATH: str = "/pkg/sycros/Agent/bin/scetm"
    SCETM_DATA: str = "/pkg/sycros/Agent/scetm.dat"
    
    # Field Mapping Settings
    VALUE_JSON_PATH: str = "alerts[].values.B"  # JSON path for value extraction
    SEVERITY_MAP_JSON: str = '{"warning":2,"warn":2,"critical":3,"crit":3,"fatal":4,"emergency":4}'
    
    # Performance Settings
    MAX_CONCURRENCY: int = 4
    EXEC_TIMEOUT_MS: int = 5000
    
    # Deduplication Settings
    DEDUP_WINDOW_SEC: int = 60
    
    # Network Settings
    REVERSE_DNS: bool = False
    MAX_REQUEST_SIZE: int = 1048576  # 1MB
    
    # Logging Settings
    LOG_LEVEL: str = "INFO"
    LOG_FORMAT: str = "json"
    
    class Config:
        env_file = ".env"
        case_sensitive = True
    
    @validator("SEVERITY_MAP_JSON")
    def validate_severity_map(cls, v: str) -> str:
        """Validate severity map JSON format."""
        try:
            severity_map = json.loads(v)
            if not isinstance(severity_map, dict):
                raise ValueError("Severity map must be a JSON object")
            for key, value in severity_map.items():
                if not isinstance(key, str) or not isinstance(value, int):
                    raise ValueError("Severity map keys must be strings and values must be integers")
                if value not in [1, 2, 3, 4]:
                    raise ValueError(f"Severity value must be 1-4, got {value}")
            return v
        except json.JSONDecodeError as e:
            raise ValueError(f"Invalid JSON in SEVERITY_MAP_JSON: {e}")
    
    @property
    def severity_map(self) -> Dict[str, int]:
        """Get parsed severity mapping."""
        return json.loads(self.SEVERITY_MAP_JSON)
    
    @property
    def is_auth_enabled(self) -> bool:
        """Check if any authentication is enabled."""
        return (
            self.HMAC_ENABLED or
            (self.BASIC_USER and self.BASIC_PASS) or
            (self.AUTHZ_SCHEME and self.AUTHZ_TOKEN)
        )
    
    def get_scetm_command_base(self) -> list[str]:
        """Get base scetm command arguments."""
        return [
            self.SCETM_PATH,
            "-f", self.SCETM_DATA,
            "-t",
            "-d"
        ]


# Global settings instance
settings = Settings() 