"""SCETM command execution with worker pool and timeout handling."""
import asyncio
import subprocess
import time
import logging
from typing import List, Dict, Any
from concurrent.futures import ThreadPoolExecutor, ProcessPoolExecutor, as_completed
from dataclasses import dataclass

from .models import MappedAlert, ExecutionResult
from .config import settings

logger = logging.getLogger(__name__)


class SCETMExecutor:
    """SCETM command executor with concurrency control."""
    
    def __init__(self, max_workers: int = None, timeout_ms: int = None):
        """
        Initialize SCETM executor.
        
        Args:
            max_workers: Maximum concurrent executions
            timeout_ms: Execution timeout in milliseconds
        """
        self.max_workers = max_workers or settings.MAX_CONCURRENCY
        self.timeout_ms = timeout_ms or settings.EXEC_TIMEOUT_MS
        self.timeout_seconds = self.timeout_ms / 1000.0
        
        # Use ThreadPoolExecutor for I/O bound subprocess calls
        self.executor = ThreadPoolExecutor(max_workers=self.max_workers)
        
        # Statistics
        self._stats = {
            "total_executions": 0,
            "successful_executions": 0,
            "failed_executions": 0,
            "timeout_executions": 0,
            "total_execution_time_ms": 0.0
        }
        self._stats_lock = asyncio.Lock()
    
    async def execute_alerts(self, alerts: List[MappedAlert]) -> List[ExecutionResult]:
        """
        Execute scetm command for multiple alerts concurrently.
        
        Args:
            alerts: List of mapped alerts to execute
            
        Returns:
            List[ExecutionResult]: Execution results
        """
        if not alerts:
            return []
        
        # Submit all tasks to executor
        loop = asyncio.get_event_loop()
        tasks = []
        
        for alert in alerts:
            task = loop.run_in_executor(
                self.executor,
                self._execute_single_alert,
                alert
            )
            tasks.append(task)
        
        # Wait for all tasks to complete
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Process results, handling any exceptions
        execution_results = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                # Create failed result for exception
                execution_results.append(ExecutionResult(
                    success=False,
                    exit_code=-1,
                    stdout="",
                    stderr=str(result),
                    duration_ms=0,
                    command=self._build_command(alerts[i]),
                    alert_key=alerts[i].dedup_key
                ))
            else:
                execution_results.append(result)
        
        return execution_results
    
    def _execute_single_alert(self, alert: MappedAlert) -> ExecutionResult:
        """
        Execute scetm command for a single alert.
        
        Args:
            alert: Mapped alert to execute
            
        Returns:
            ExecutionResult: Execution result
        """
        command = self._build_command(alert)
        start_time = time.time()
        
        try:
            # Execute command with timeout
            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=self.timeout_seconds,
                check=False  # Don't raise exception on non-zero exit code
            )
            
            end_time = time.time()
            duration_ms = (end_time - start_time) * 1000
            
            success = result.returncode == 0
            
            # Update statistics
            asyncio.create_task(self._update_stats(success, duration_ms))
            
            execution_result = ExecutionResult(
                success=success,
                exit_code=result.returncode,
                stdout=result.stdout,
                stderr=result.stderr,
                duration_ms=duration_ms,
                command=command,
                alert_key=alert.dedup_key
            )
            
            # Log execution result
            self._log_execution_result(alert, execution_result)
            
            return execution_result
            
        except subprocess.TimeoutExpired:
            end_time = time.time()
            duration_ms = (end_time - start_time) * 1000
            
            # Update timeout statistics
            asyncio.create_task(self._update_stats(False, duration_ms, timeout=True))
            
            execution_result = ExecutionResult(
                success=False,
                exit_code=-1,
                stdout="",
                stderr=f"Command timed out after {self.timeout_seconds} seconds",
                duration_ms=duration_ms,
                command=command,
                alert_key=alert.dedup_key
            )
            
            logger.warning(
                f"SCETM command timed out for alert {alert.dedup_key}: {command}"
            )
            
            return execution_result
            
        except Exception as e:
            end_time = time.time()
            duration_ms = (end_time - start_time) * 1000
            
            # Update failure statistics
            asyncio.create_task(self._update_stats(False, duration_ms))
            
            execution_result = ExecutionResult(
                success=False,
                exit_code=-1,
                stdout="",
                stderr=f"Execution error: {str(e)}",
                duration_ms=duration_ms,
                command=command,
                alert_key=alert.dedup_key
            )
            
            logger.error(
                f"SCETM command execution failed for alert {alert.dedup_key}: {e}",
                exc_info=True
            )
            
            return execution_result
    
    def _build_command(self, alert: MappedAlert) -> List[str]:
        """
        Build scetm command for alert.
        
        Args:
            alert: Mapped alert
            
        Returns:
            List[str]: Command arguments
        """
        base_command = settings.get_scetm_command_base()
        command = base_command + [alert.scetm_data, "GRAFANA_WEBHOOK"]
        return command
    
    def _log_execution_result(self, alert: MappedAlert, result: ExecutionResult) -> None:
        """Log execution result."""
        log_data = {
            "alert_key": alert.dedup_key,
            "ip": alert.ip,
            "hostname": alert.hostname,
            "resource": alert.resource,
            "value": alert.value,
            "severity_code": alert.severity_code,
            "status": alert.status,
            "command": result.command,
            "exit_code": result.exit_code,
            "duration_ms": result.duration_ms,
            "success": result.success
        }
        
        if result.success:
            logger.info(f"SCETM execution successful", extra=log_data)
        else:
            log_data["stderr"] = result.stderr
            logger.error(f"SCETM execution failed", extra=log_data)
    
    async def _update_stats(self, success: bool, duration_ms: float, timeout: bool = False) -> None:
        """Update execution statistics."""
        async with self._stats_lock:
            self._stats["total_executions"] += 1
            self._stats["total_execution_time_ms"] += duration_ms
            
            if timeout:
                self._stats["timeout_executions"] += 1
            elif success:
                self._stats["successful_executions"] += 1
            else:
                self._stats["failed_executions"] += 1
    
    async def get_stats(self) -> Dict[str, Any]:
        """Get execution statistics."""
        async with self._stats_lock:
            stats = self._stats.copy()
            
            # Calculate average execution time
            if stats["total_executions"] > 0:
                stats["avg_execution_time_ms"] = (
                    stats["total_execution_time_ms"] / stats["total_executions"]
                )
            else:
                stats["avg_execution_time_ms"] = 0.0
            
            # Calculate success rate
            if stats["total_executions"] > 0:
                stats["success_rate"] = (
                    stats["successful_executions"] / stats["total_executions"]
                )
            else:
                stats["success_rate"] = 0.0
            
            return stats
    
    def shutdown(self) -> None:
        """Shutdown executor and cleanup resources."""
        self.executor.shutdown(wait=True)


# Global executor instance
scetm_executor = SCETMExecutor() 