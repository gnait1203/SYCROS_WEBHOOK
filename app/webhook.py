"""Webhook endpoints and request handling."""
import logging
import time
from typing import Dict, Any, List, Union
from datetime import datetime

from fastapi import FastAPI, Request, HTTPException, status, Depends
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError

from .models import (
    GrafanaWebhookPayload,
    CustomWebhookPayload, 
    WebhookResponse,
    ErrorResponse,
    HealthResponse,
    MetricsData
)
from .auth import authenticate_request, AuthenticationError
from .parser import PayloadParser
from .dedup import alert_deduplicator
from .executor import scetm_executor
from .config import settings

logger = logging.getLogger(__name__)

# Application start time for uptime calculation
APP_START_TIME = time.time()


def create_app() -> FastAPI:
    """Create and configure FastAPI application."""
    app = FastAPI(
        title="SYCROS Grafana Webhook Adapter",
        description="Webhook adapter to convert Grafana alerts to SCETM commands",
        version="0.1.0",
        docs_url="/docs" if settings.LOG_LEVEL == "DEBUG" else None,
        redoc_url="/redoc" if settings.LOG_LEVEL == "DEBUG" else None
    )
    
    # Add middleware
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )
    
    # Request size limit middleware would go here if needed
    
    # Register exception handlers
    app.add_exception_handler(AuthenticationError, auth_exception_handler)
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    app.add_exception_handler(Exception, general_exception_handler)
    
    # Register routes
    app.add_api_route("/webhook/grafana", grafana_webhook, methods=["POST"])
    app.add_api_route("/healthz", health_check, methods=["GET"])
    app.add_api_route("/ready", readiness_check, methods=["GET"])
    app.add_api_route("/metrics", metrics_endpoint, methods=["GET"])
    
    return app


async def grafana_webhook(request: Request) -> Union[WebhookResponse, JSONResponse]:
    """
    Handle Grafana webhook requests.
    
    Args:
        request: FastAPI request object
        
    Returns:
        WebhookResponse: Success response with execution count
    """
    start_time = time.time()
    
    try:
        # Authenticate request
        await authenticate_request(request)
        
        # Parse JSON payload
        try:
            raw_payload = await request.json()
        except Exception as e:
            logger.error(f"Failed to parse JSON payload: {e}")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=ErrorResponse(
                    code="INVALID_JSON",
                    message="Invalid JSON payload",
                    detail=str(e)
                ).dict()
            )
        
        # Parse payload into appropriate model
        try:
            payload = PayloadParser.parse_payload(raw_payload)
        except ValidationError as e:
            logger.error(f"Payload validation failed: {e}")
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=ErrorResponse(
                    code="VALIDATION_ERROR", 
                    message="Payload validation failed",
                    detail=str(e)
                ).dict()
            )
        
        # Map alerts to execution format
        try:
            mapped_alerts = PayloadParser.map_alerts(payload)
        except Exception as e:
            logger.error(f"Alert mapping failed: {e}")
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=ErrorResponse(
                    code="MAPPING_ERROR",
                    message="Failed to map alert fields",
                    detail=str(e)
                ).dict()
            )
        
        if not mapped_alerts:
            logger.warning("No valid alerts found in payload")
            return WebhookResponse(
                ok=True,
                executed=0,
                message="No valid alerts to process"
            )
        
        # Filter duplicates
        alerts_to_execute = []
        for alert in mapped_alerts:
            if alert_deduplicator.should_execute(alert):
                alerts_to_execute.append(alert)
            else:
                logger.debug(f"Skipping duplicate alert: {alert.dedup_key}")
        
        if not alerts_to_execute:
            logger.info(f"All {len(mapped_alerts)} alerts were duplicates, skipping execution")
            return WebhookResponse(
                ok=True,
                executed=0,
                message="All alerts were duplicates"
            )
        
        # Execute alerts
        try:
            execution_results = await scetm_executor.execute_alerts(alerts_to_execute)
        except Exception as e:
            logger.error(f"Alert execution failed: {e}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=ErrorResponse(
                    code="EXECUTION_ERROR",
                    message="Failed to execute alerts",
                    detail=str(e)
                ).dict()
            )
        
        # Count successful executions
        successful_executions = sum(1 for result in execution_results if result.success)
        failed_executions = len(execution_results) - successful_executions
        
        # Log access information
        end_time = time.time()
        duration_ms = (end_time - start_time) * 1000
        
        logger.info(
            f"Webhook processed successfully",
            extra={
                "remote_addr": request.client.host if request.client else "unknown",
                "alerts_received": len(mapped_alerts),
                "alerts_executed": len(alerts_to_execute),
                "successful_executions": successful_executions,
                "failed_executions": failed_executions,
                "duration_ms": duration_ms
            }
        )
        
        return WebhookResponse(
            ok=True,
            executed=successful_executions,
            message=f"Successfully executed {successful_executions} alerts"
        )
        
    except HTTPException:
        # Re-raise HTTP exceptions as-is
        raise
    except Exception as e:
        logger.error(f"Unexpected error processing webhook: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=ErrorResponse(
                code="INTERNAL_ERROR",
                message="Internal server error",
                detail=str(e)
            ).dict()
        )


async def health_check() -> HealthResponse:
    """Health check endpoint."""
    return HealthResponse(
        status="healthy",
        timestamp=datetime.utcnow(),
        version="0.1.0"
    )


async def readiness_check() -> HealthResponse:
    """Readiness check endpoint."""
    # In a more complex system, this would check dependencies like databases
    return HealthResponse(
        status="ready",
        timestamp=datetime.utcnow(),
        version="0.1.0"
    )


async def metrics_endpoint() -> Dict[str, Any]:
    """Metrics endpoint for monitoring."""
    current_time = time.time()
    uptime_seconds = current_time - APP_START_TIME
    
    # Get statistics from various components
    executor_stats = await scetm_executor.get_stats()
    dedup_stats = alert_deduplicator.get_stats()
    
    metrics = {
        "uptime_seconds": uptime_seconds,
        "executor": executor_stats,
        "deduplication": dedup_stats,
        "configuration": {
            "max_concurrency": settings.MAX_CONCURRENCY,
            "exec_timeout_ms": settings.EXEC_TIMEOUT_MS,
            "dedup_window_sec": settings.DEDUP_WINDOW_SEC,
            "hmac_enabled": settings.HMAC_ENABLED,
            "auth_enabled": settings.is_auth_enabled
        }
    }
    
    return metrics


# Exception handlers

async def auth_exception_handler(request: Request, exc: AuthenticationError) -> JSONResponse:
    """Handle authentication errors."""
    logger.warning(f"Authentication failed for {request.client.host if request.client else 'unknown'}: {exc.detail}")
    return JSONResponse(
        status_code=exc.status_code,
        content=ErrorResponse(
            code="AUTH_FAILED",
            message="Authentication failed",
            detail=exc.detail
        ).dict()
    )


async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    """Handle request validation errors."""
    logger.error(f"Request validation failed: {exc}")
    return JSONResponse(
        status_code=status.HTTP_400_BAD_REQUEST,
        content=ErrorResponse(
            code="VALIDATION_ERROR",
            message="Request validation failed",
            detail=str(exc)
        ).dict()
    )


async def general_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Handle general exceptions."""
    logger.error(f"Unhandled exception: {exc}", exc_info=True)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content=ErrorResponse(
            code="INTERNAL_ERROR", 
            message="Internal server error",
            detail=str(exc) if settings.LOG_LEVEL == "DEBUG" else "An unexpected error occurred"
        ).dict()
    )


# Create the FastAPI app instance
app = create_app() 