"""Authentication and authorization functions."""
import hmac
import hashlib
import base64
import time
from typing import Optional, Tuple
from fastapi import HTTPException, Request, status
from fastapi.security import HTTPBasic, HTTPBearer
from fastapi.security.utils import get_authorization_scheme_param

from .config import settings


security_basic = HTTPBasic(auto_error=False)
security_bearer = HTTPBearer(auto_error=False)


class AuthenticationError(HTTPException):
    """Authentication failed exception."""
    
    def __init__(self, detail: str = "Authentication failed"):
        super().__init__(status_code=status.HTTP_401_UNAUTHORIZED, detail=detail)


class HMACValidator:
    """HMAC signature validation."""
    
    @staticmethod
    def validate_signature(
        request_body: bytes,
        signature: str,
        timestamp: Optional[str] = None
    ) -> bool:
        """Validate HMAC signature for Grafana webhook."""
        if not settings.HMAC_ENABLED or not settings.HMAC_SECRET:
            return True  # HMAC disabled
        
        # Grafana HMAC format: sha256=<hex_signature>
        if not signature.startswith("sha256="):
            return False
        
        hex_signature = signature[7:]  # Remove "sha256=" prefix
        
        # Prepare payload for HMAC calculation
        if timestamp and settings.HMAC_TS_HEADER:
            # Include timestamp in payload if provided
            payload = f"{timestamp}:{request_body.decode('utf-8')}"
        else:
            payload = request_body.decode('utf-8')
        
        # Calculate expected signature
        expected_signature = hmac.new(
            settings.HMAC_SECRET.encode('utf-8'),
            payload.encode('utf-8'),
            hashlib.sha256
        ).hexdigest()
        
        # Compare signatures using secure comparison
        return hmac.compare_digest(hex_signature.lower(), expected_signature.lower())
    
    @staticmethod
    def validate_timestamp(timestamp: Optional[str]) -> bool:
        """Validate timestamp to prevent replay attacks."""
        if not timestamp or not settings.HMAC_TS_HEADER:
            return True  # Timestamp validation disabled
        
        try:
            ts = int(timestamp)
            current_time = int(time.time())
            age = current_time - ts
            
            # Check if timestamp is within acceptable range
            return 0 <= age <= settings.HMAC_MAX_AGE_SECONDS
        except (ValueError, TypeError):
            return False


class BasicAuthValidator:
    """Basic authentication validation."""
    
    @staticmethod
    def validate_credentials(username: str, password: str) -> bool:
        """Validate basic auth credentials."""
        if not settings.BASIC_USER or not settings.BASIC_PASS:
            return True  # Basic auth disabled
        
        return (
            username == settings.BASIC_USER and
            password == settings.BASIC_PASS
        )


class AuthorizationValidator:
    """Authorization header validation."""
    
    @staticmethod
    def validate_token(scheme: str, token: str) -> bool:
        """Validate authorization token."""
        if not settings.AUTHZ_SCHEME or not settings.AUTHZ_TOKEN:
            return True  # Authorization disabled
        
        return (
            scheme.lower() == settings.AUTHZ_SCHEME.lower() and
            token == settings.AUTHZ_TOKEN
        )


async def authenticate_request(request: Request) -> bool:
    """
    Authenticate incoming request using enabled authentication methods.
    
    Returns:
        bool: True if authenticated or no auth required, False otherwise
        
    Raises:
        AuthenticationError: If authentication fails
    """
    if not settings.is_auth_enabled:
        return True  # No authentication required
    
    # Read request body for HMAC validation
    request_body = await request.body()
    
    # HMAC Authentication
    if settings.HMAC_ENABLED:
        signature = request.headers.get(settings.HMAC_HEADER)
        timestamp = None
        
        if settings.HMAC_TS_HEADER:
            timestamp = request.headers.get(settings.HMAC_TS_HEADER)
        
        if not signature:
            raise AuthenticationError("HMAC signature required")
        
        # Validate timestamp first (if enabled)
        if not HMACValidator.validate_timestamp(timestamp):
            raise AuthenticationError("Invalid or expired timestamp")
        
        # Validate HMAC signature
        if not HMACValidator.validate_signature(request_body, signature, timestamp):
            raise AuthenticationError("Invalid HMAC signature")
        
        return True
    
    # Basic Authentication
    if settings.BASIC_USER and settings.BASIC_PASS:
        authorization = request.headers.get("authorization")
        if not authorization:
            raise AuthenticationError("Basic authentication required")
        
        scheme, param = get_authorization_scheme_param(authorization)
        if scheme.lower() != "basic":
            raise AuthenticationError("Basic authentication required")
        
        try:
            credentials = base64.b64decode(param).decode('utf-8')
            username, password = credentials.split(":", 1)
        except (ValueError, UnicodeDecodeError):
            raise AuthenticationError("Invalid basic auth format")
        
        if not BasicAuthValidator.validate_credentials(username, password):
            raise AuthenticationError("Invalid credentials")
        
        return True
    
    # Authorization Header Authentication
    if settings.AUTHZ_SCHEME and settings.AUTHZ_TOKEN:
        authorization = request.headers.get("authorization")
        if not authorization:
            raise AuthenticationError("Authorization header required")
        
        scheme, token = get_authorization_scheme_param(authorization)
        if not AuthorizationValidator.validate_token(scheme, token):
            raise AuthenticationError("Invalid authorization token")
        
        return True
    
    # Should not reach here if is_auth_enabled is True
    return True 