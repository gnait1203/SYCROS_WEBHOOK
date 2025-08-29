"""Main entry point for SYCROS Grafana Webhook Adapter."""
import asyncio
import logging
import signal
import sys
from contextlib import asynccontextmanager
from typing import AsyncGenerator

import uvicorn
from fastapi import FastAPI

from app.logging_config import setup_logging
from app.webhook import app
from app.config import settings
from app.executor import scetm_executor

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan manager."""
    # Startup
    setup_logging()
    logger.info("Starting SYCROS Grafana Webhook Adapter")
    logger.info(f"Configuration: Port={settings.PORT}, Auth={settings.is_auth_enabled}, "
                f"MaxConcurrency={settings.MAX_CONCURRENCY}")
    
    yield
    
    # Shutdown
    logger.info("Shutting down SYCROS Grafana Webhook Adapter")
    scetm_executor.shutdown()
    logger.info("Shutdown complete")


# Apply lifespan to the app
app.router.lifespan_context = lifespan


def main():
    """Main entry point."""
    # Setup logging first
    setup_logging()
    
    # Log startup information
    logger.info("Initializing SYCROS Grafana Webhook Adapter")
    logger.info(f"Version: 0.1.0")
    logger.info(f"Python: {sys.version}")
    logger.info(f"Settings loaded: Port={settings.PORT}")
    
    # Validate configuration
    if settings.HMAC_ENABLED and not settings.HMAC_SECRET:
        logger.error("HMAC_ENABLED is True but HMAC_SECRET is not set")
        sys.exit(1)
    
    if settings.BASIC_USER and not settings.BASIC_PASS:
        logger.error("BASIC_USER is set but BASIC_PASS is not set")
        sys.exit(1)
    
    if settings.AUTHZ_SCHEME and not settings.AUTHZ_TOKEN:
        logger.error("AUTHZ_SCHEME is set but AUTHZ_TOKEN is not set") 
        sys.exit(1)
    
    # Run the application
    try:
        uvicorn.run(
            "main:app",
            host=settings.HOST,
            port=settings.PORT,
            log_level=settings.LOG_LEVEL.lower(),
            access_log=False,  # We handle access logging in the webhook handler
            reload=False,
            workers=1  # Single worker for simplicity and shared state
        )
    except KeyboardInterrupt:
        logger.info("Received interrupt signal, shutting down...")
    except Exception as e:
        logger.error(f"Application failed to start: {e}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
