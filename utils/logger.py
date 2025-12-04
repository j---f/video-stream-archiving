"""
Structured Logging Utility for Video Stream Archiving System

This module provides a centralized logging utility with structured logging
capabilities optimized for AWS Lambda and CloudWatch Logs.
"""

import json
import os
import sys
import time
import traceback
from datetime import datetime
from typing import Dict, Any, Optional
from enum import Enum


class LogLevel(Enum):
    """Enumeration for log levels."""
    DEBUG = "DEBUG"
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"
    CRITICAL = "CRITICAL"


class StructuredLogger:
    """
    Structured logger for AWS Lambda with CloudWatch integration.
    
    Provides consistent logging format with correlation IDs, metrics,
    and structured data for better searchability and monitoring.
    """
    
    def __init__(self, name: str, level: LogLevel = LogLevel.INFO):
        """
        Initialize the structured logger.
        
        Args:
            name: Logger name (typically the Lambda function name)
            level: Minimum log level to output
        """
        self.name = name
        self.level = level
        self.correlation_id = None
        self.request_id = None
        self.function_name = os.environ.get('AWS_LAMBDA_FUNCTION_NAME', 'unknown')
        self.function_version = os.environ.get('AWS_LAMBDA_FUNCTION_VERSION', 'unknown')
        self.region = os.environ.get('AWS_REGION', 'unknown')
        self.environment = os.environ.get('ENVIRONMENT', 'development')
        
        # Set up log level priority for comparison
        self.level_priority = {
            LogLevel.DEBUG: 10,
            LogLevel.INFO: 20,
            LogLevel.WARNING: 30,
            LogLevel.ERROR: 40,
            LogLevel.CRITICAL: 50
        }
    
    def set_correlation_id(self, correlation_id: str) -> None:
        """Set correlation ID for request tracing."""
        self.correlation_id = correlation_id
    
    def set_request_id(self, request_id: str) -> None:
        """Set AWS Lambda request ID."""
        self.request_id = request_id
    
    def _should_log(self, level: LogLevel) -> bool:
        """Check if the given log level should be logged."""
        return self.level_priority[level] >= self.level_priority[self.level]
    
    def _create_log_entry(self, level: LogLevel, message: str, **kwargs) -> Dict[str, Any]:
        """Create a structured log entry."""
        log_entry = {
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "level": level.value,
            "logger": self.name,
            "message": message,
            "function_name": self.function_name,
            "function_version": self.function_version,
            "region": self.region,
            "environment": self.environment
        }
        
        if self.correlation_id:
            log_entry["correlation_id"] = self.correlation_id
        
        if self.request_id:
            log_entry["request_id"] = self.request_id
        
        # Add any additional fields
        log_entry.update(kwargs)
        
        return log_entry
    
    def _log(self, level: LogLevel, message: str, **kwargs) -> None:
        """Internal logging method."""
        if not self._should_log(level):
            return
        
        log_entry = self._create_log_entry(level, message, **kwargs)
        
        # Output to stdout/stderr based on level
        if level in [LogLevel.ERROR, LogLevel.CRITICAL]:
            print(json.dumps(log_entry), file=sys.stderr)
        else:
            print(json.dumps(log_entry))
    
    def debug(self, message: str, **kwargs) -> None:
        """Log debug message."""
        self._log(LogLevel.DEBUG, message, **kwargs)
    
    def info(self, message: str, **kwargs) -> None:
        """Log info message."""
        self._log(LogLevel.INFO, message, **kwargs)
    
    def warning(self, message: str, **kwargs) -> None:
        """Log warning message."""
        self._log(LogLevel.WARNING, message, **kwargs)
    
    def error(self, message: str, exception: Optional[Exception] = None, **kwargs) -> None:
        """Log error message with optional exception details."""
        if exception:
            kwargs["exception_type"] = type(exception).__name__
            kwargs["exception_message"] = str(exception)
            kwargs["stack_trace"] = traceback.format_exc()
        
        self._log(LogLevel.ERROR, message, **kwargs)
    
    def critical(self, message: str, exception: Optional[Exception] = None, **kwargs) -> None:
        """Log critical message with optional exception details."""
        if exception:
            kwargs["exception_type"] = type(exception).__name__
            kwargs["exception_message"] = str(exception)
            kwargs["stack_trace"] = traceback.format_exc()
        
        self._log(LogLevel.CRITICAL, message, **kwargs)
    
    def log_metric(self, metric_name: str, value: float, unit: str = "Count", **kwargs) -> None:
        """
        Log a custom metric for CloudWatch extraction.
        
        Args:
            metric_name: Name of the metric
            value: Metric value
            unit: Unit of measurement (Count, Seconds, Bytes, Percent, etc.)
            **kwargs: Additional dimensions for the metric
        """
        metric_data = {
            "metric_name": metric_name,
            "value": value,
            "unit": unit,
            "timestamp": datetime.utcnow().isoformat() + "Z"
        }
        metric_data.update(kwargs)
        
        self.info("Metric recorded", **metric_data)
    
    def log_function_start(self, event: Dict[str, Any], **kwargs) -> None:
        """Log function start with event details."""
        self.info(
            "Function started",
            event_source=event.get('source', 'unknown'),
            event_type=event.get('detail-type', 'unknown'),
            **kwargs
        )
    
    def log_function_end(self, duration_ms: int, **kwargs) -> None:
        """Log function end with duration."""
        self.info(
            "Function completed",
            duration_ms=duration_ms,
            **kwargs
        )
        self.log_metric("FunctionDuration", duration_ms, "Milliseconds")
    
    def log_api_call(self, api_name: str, endpoint: str, method: str, 
                     status_code: Optional[int] = None, duration_ms: Optional[int] = None, **kwargs) -> None:
        """Log API call details."""
        api_data = {
            "api_name": api_name,
            "endpoint": endpoint,
            "method": method
        }
        
        if status_code:
            api_data["status_code"] = status_code
        
        if duration_ms:
            api_data["duration_ms"] = duration_ms
        
        api_data.update(kwargs)
        
        level = LogLevel.ERROR if status_code and status_code >= 400 else LogLevel.INFO
        self._log(level, f"API call: {api_name}", **api_data)
        
        if duration_ms:
            self.log_metric("APICallDuration", duration_ms, "Milliseconds", api_name=api_name)
    
    def log_stream_detection(self, platform: str, channel_id: str, is_live: bool, **kwargs) -> None:
        """Log stream detection results."""
        detection_data = {
            "platform": platform,
            "channel_id": channel_id,
            "is_live": is_live
        }
        detection_data.update(kwargs)
        
        self.info("Stream detection completed", **detection_data)
        self.log_metric("StreamDetection", 1, "Count", platform=platform, is_live=str(is_live))
    
    def log_video_ingestion(self, platform: str, stream_id: str, 
                           file_size_bytes: int, duration_seconds: int, **kwargs) -> None:
        """Log video ingestion completion."""
        ingestion_data = {
            "platform": platform,
            "stream_id": stream_id,
            "file_size_bytes": file_size_bytes,
            "duration_seconds": duration_seconds
        }
        ingestion_data.update(kwargs)
        
        self.info("Video ingestion completed", **ingestion_data)
        self.log_metric("VideoIngestionSize", file_size_bytes, "Bytes", platform=platform)
        self.log_metric("VideoIngestionDuration", duration_seconds, "Seconds", platform=platform)
    
    def log_error_with_context(self, operation: str, error: Exception, context: Dict[str, Any] = None) -> None:
        """Log error with operational context."""
        error_data = {
            "operation": operation,
            "error_type": type(error).__name__,
            "error_message": str(error),
            "stack_trace": traceback.format_exc()
        }
        
        if context:
            error_data.update(context)
        
        self.error(f"Error in {operation}", exception=error, **error_data)


class LoggerManager:
    """Manager for creating and reusing logger instances."""
    
    _loggers: Dict[str, StructuredLogger] = {}
    
    @classmethod
    def get_logger(cls, name: str, level: LogLevel = LogLevel.INFO) -> StructuredLogger:
        """
        Get or create a logger instance.
        
        Args:
            name: Logger name
            level: Log level
            
        Returns:
            StructuredLogger instance
        """
        if name not in cls._loggers:
            cls._loggers[name] = StructuredLogger(name, level)
        
        return cls._loggers[name]
    
    @classmethod
    def set_global_level(cls, level: LogLevel) -> None:
        """Set log level for all existing loggers."""
        for logger in cls._loggers.values():
            logger.level = level


# Convenience function for getting a logger
def get_logger(name: str, level: LogLevel = LogLevel.INFO) -> StructuredLogger:
    """Get a structured logger instance."""
    return LoggerManager.get_logger(name, level)


# Lambda handler decorator for automatic logging
def log_function_execution(logger_name: Optional[str] = None):
    """
    Decorator for Lambda functions to add automatic logging.
    
    Args:
        logger_name: Name for the logger (defaults to function name)
    """
    def decorator(func):
        def wrapper(event, context):
            # Get or create logger
            name = logger_name or func.__name__
            logger = get_logger(name)
            
            # Set request ID from Lambda context
            if hasattr(context, 'aws_request_id'):
                logger.set_request_id(context.aws_request_id)
            
            # Extract correlation ID from event if present
            correlation_id = None
            if isinstance(event, dict):
                correlation_id = event.get('correlation_id') or event.get('detail', {}).get('correlation_id')
            
            if correlation_id:
                logger.set_correlation_id(correlation_id)
            
            # Log function start
            start_time = time.time()
            logger.log_function_start(event)
            
            try:
                # Execute the function
                result = func(event, context)
                
                # Log successful completion
                duration_ms = int((time.time() - start_time) * 1000)
                logger.log_function_end(duration_ms)
                
                return result
            
            except Exception as e:
                # Log error
                duration_ms = int((time.time() - start_time) * 1000)
                logger.log_error_with_context("function_execution", e, {"duration_ms": duration_ms})
                raise
        
        return wrapper
    return decorator