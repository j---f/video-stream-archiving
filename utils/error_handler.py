"""
Error Handling Utility for Video Stream Archiving System

This module provides centralized error handling with retry logic,
circuit breaker pattern, and error classification for Lambda functions.
"""

import asyncio
import time
import traceback
from datetime import datetime, timedelta
from enum import Enum
from typing import Dict, Any, Optional, Callable, List, Union
from functools import wraps
from dataclasses import dataclass, field

from .logger import get_logger, LogLevel


class ErrorSeverity(Enum):
    """Enumeration for error severity levels."""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class ErrorCategory(Enum):
    """Enumeration for error categories."""
    NETWORK = "network"
    API = "api"
    AUTHENTICATION = "authentication"
    RATE_LIMIT = "rate_limit"
    VALIDATION = "validation"
    SYSTEM = "system"
    BUSINESS = "business"
    TIMEOUT = "timeout"
    UNKNOWN = "unknown"


@dataclass
class ErrorInfo:
    """Data class representing error information."""
    error_type: str
    error_message: str
    category: ErrorCategory
    severity: ErrorSeverity
    retry_count: int = 0
    timestamp: datetime = field(default_factory=datetime.utcnow)
    context: Dict[str, Any] = field(default_factory=dict)
    stack_trace: Optional[str] = None


class CircuitBreakerState(Enum):
    """Circuit breaker states."""
    CLOSED = "closed"      # Normal operation
    OPEN = "open"          # Circuit is open, calls fail fast
    HALF_OPEN = "half_open"  # Testing if service has recovered


class CircuitBreaker:
    """
    Circuit breaker implementation for preventing cascading failures.
    """
    
    def __init__(self, 
                 failure_threshold: int = 5,
                 recovery_timeout: int = 60,
                 expected_exception: type = Exception):
        """
        Initialize circuit breaker.
        
        Args:
            failure_threshold: Number of failures before opening circuit
            recovery_timeout: Seconds to wait before trying again
            expected_exception: Exception type to count as failure
        """
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.expected_exception = expected_exception
        
        self.failure_count = 0
        self.last_failure_time: Optional[datetime] = None
        self.state = CircuitBreakerState.CLOSED
        
        self.logger = get_logger("CircuitBreaker")
    
    def __call__(self, func: Callable) -> Callable:
        """Decorator to apply circuit breaker to a function."""
        @wraps(func)
        def wrapper(*args, **kwargs):
            return self.call(func, *args, **kwargs)
        return wrapper
    
    def call(self, func: Callable, *args, **kwargs):
        """Execute function with circuit breaker protection."""
        if self.state == CircuitBreakerState.OPEN:
            if self._should_attempt_reset():
                self.state = CircuitBreakerState.HALF_OPEN
                self.logger.info("Circuit breaker transitioning to HALF_OPEN")
            else:
                raise Exception("Circuit breaker is OPEN")
        
        try:
            result = func(*args, **kwargs)
            self._on_success()
            return result
        except self.expected_exception as e:
            self._on_failure()
            raise e
    
    def _should_attempt_reset(self) -> bool:
        """Check if circuit breaker should attempt to reset."""
        return (self.last_failure_time and 
                datetime.utcnow() - self.last_failure_time > 
                timedelta(seconds=self.recovery_timeout))
    
    def _on_success(self) -> None:
        """Handle successful call."""
        if self.state == CircuitBreakerState.HALF_OPEN:
            self.state = CircuitBreakerState.CLOSED
            self.logger.info("Circuit breaker transitioning to CLOSED")
        
        self.failure_count = 0
    
    def _on_failure(self) -> None:
        """Handle failed call."""
        self.failure_count += 1
        self.last_failure_time = datetime.utcnow()
        
        if self.failure_count >= self.failure_threshold:
            self.state = CircuitBreakerState.OPEN
            self.logger.warning(
                f"Circuit breaker transitioning to OPEN after {self.failure_count} failures"
            )


class RetryPolicy:
    """
    Retry policy configuration with exponential backoff.
    """
    
    def __init__(self,
                 max_attempts: int = 3,
                 base_delay: float = 1.0,
                 max_delay: float = 60.0,
                 exponential_base: float = 2.0,
                 jitter: bool = True):
        """
        Initialize retry policy.
        
        Args:
            max_attempts: Maximum number of retry attempts
            base_delay: Initial delay between retries in seconds
            max_delay: Maximum delay between retries in seconds
            exponential_base: Base for exponential backoff
            jitter: Whether to add random jitter to delays
        """
        self.max_attempts = max_attempts
        self.base_delay = base_delay
        self.max_delay = max_delay
        self.exponential_base = exponential_base
        self.jitter = jitter
    
    def get_delay(self, attempt: int) -> float:
        """
        Calculate delay for given attempt number.
        
        Args:
            attempt: Attempt number (0-based)
            
        Returns:
            Delay in seconds
        """
        delay = self.base_delay * (self.exponential_base ** attempt)
        delay = min(delay, self.max_delay)
        
        if self.jitter:
            import random
            delay *= (0.5 + random.random() * 0.5)  # Add 0-50% jitter
        
        return delay
    
    def should_retry(self, exception: Exception) -> bool:
        """
        Determine if exception should trigger a retry.
        
        Args:
            exception: Exception that occurred
            
        Returns:
            True if should retry, False otherwise
        """
        # Don't retry authentication or validation errors
        if isinstance(exception, (ValueError, TypeError, PermissionError)):
            return False
        
        # Retry network and timeout errors
        if isinstance(exception, (ConnectionError, TimeoutError)):
            return True
        
        # Default to retry for unknown exceptions
        return True


class ErrorHandler:
    """
    Centralized error handler with classification and reporting.
    """
    
    def __init__(self, service_name: str):
        """
        Initialize error handler.
        
        Args:
            service_name: Name of the service/module
        """
        self.service_name = service_name
        self.logger = get_logger(f"ErrorHandler.{service_name}")
        self.error_history: List[ErrorInfo] = []
        self.max_history_size = 1000
    
    def classify_error(self, exception: Exception) -> ErrorCategory:
        """
        Classify error into category.
        
        Args:
            exception: Exception to classify
            
        Returns:
            Error category
        """
        exception_type = type(exception).__name__
        error_message = str(exception).lower()
        
        # Network errors
        if any(keyword in error_message for keyword in ['connection', 'network', 'dns', 'socket']):
            return ErrorCategory.NETWORK
        
        # API errors
        if any(keyword in error_message for keyword in ['api', 'http', 'response']):
            return ErrorCategory.API
        
        # Authentication errors
        if any(keyword in error_message for keyword in ['auth', 'unauthorized', 'forbidden', 'token']):
            return ErrorCategory.AUTHENTICATION
        
        # Rate limit errors
        if any(keyword in error_message for keyword in ['rate limit', 'quota', 'throttle']):
            return ErrorCategory.RATE_LIMIT
        
        # Timeout errors
        if any(keyword in error_message for keyword in ['timeout', 'deadline']):
            return ErrorCategory.TIMEOUT
        
        # Validation errors
        if exception_type in ['ValueError', 'TypeError', 'ValidationError']:
            return ErrorCategory.VALIDATION
        
        # System errors
        if exception_type in ['MemoryError', 'OSError', 'IOError']:
            return ErrorCategory.SYSTEM
        
        return ErrorCategory.UNKNOWN
    
    def get_severity(self, category: ErrorCategory, exception: Exception) -> ErrorSeverity:
        """
        Determine error severity based on category and exception.
        
        Args:
            category: Error category
            exception: Exception that occurred
            
        Returns:
            Error severity
        """
        if category in [ErrorCategory.AUTHENTICATION, ErrorCategory.SYSTEM]:
            return ErrorSeverity.CRITICAL
        elif category in [ErrorCategory.API, ErrorCategory.NETWORK]:
            return ErrorSeverity.HIGH
        elif category == ErrorCategory.RATE_LIMIT:
            return ErrorSeverity.MEDIUM
        else:
            return ErrorSeverity.LOW
    
    def handle_error(self, 
                    exception: Exception,
                    context: Dict[str, Any] = None,
                    retry_count: int = 0) -> ErrorInfo:
        """
        Handle and log error with classification.
        
        Args:
            exception: Exception that occurred
            context: Additional context information
            retry_count: Number of retry attempts made
            
        Returns:
            ErrorInfo object with error details
        """
        category = self.classify_error(exception)
        severity = self.get_severity(category, exception)
        
        error_info = ErrorInfo(
            error_type=type(exception).__name__,
            error_message=str(exception),
            category=category,
            severity=severity,
            retry_count=retry_count,
            context=context or {},
            stack_trace=traceback.format_exc()
        )
        
        # Store in history
        self.error_history.append(error_info)
        if len(self.error_history) > self.max_history_size:
            self.error_history.pop(0)
        
        # Log error
        log_method = {
            ErrorSeverity.LOW: self.logger.warning,
            ErrorSeverity.MEDIUM: self.logger.error,
            ErrorSeverity.HIGH: self.logger.error,
            ErrorSeverity.CRITICAL: self.logger.critical
        }.get(severity, self.logger.error)
        
        log_method(
            f"Error handled in {self.service_name}",
            error_type=error_info.error_type,
            error_message=error_info.error_message,
            category=error_info.category.value,
            severity=error_info.severity.value,
            retry_count=error_info.retry_count,
            **error_info.context
        )
        
        return error_info
    
    def get_error_stats(self, hours: int = 24) -> Dict[str, Any]:
        """
        Get error statistics for the specified time period.
        
        Args:
            hours: Number of hours to look back
            
        Returns:
            Error statistics dictionary
        """
        cutoff_time = datetime.utcnow() - timedelta(hours=hours)
        recent_errors = [e for e in self.error_history if e.timestamp > cutoff_time]
        
        stats = {
            "total_errors": len(recent_errors),
            "by_category": {},
            "by_severity": {},
            "by_type": {}
        }
        
        for error in recent_errors:
            # Count by category
            category = error.category.value
            stats["by_category"][category] = stats["by_category"].get(category, 0) + 1
            
            # Count by severity
            severity = error.severity.value
            stats["by_severity"][severity] = stats["by_severity"].get(severity, 0) + 1
            
            # Count by type
            error_type = error.error_type
            stats["by_type"][error_type] = stats["by_type"].get(error_type, 0) + 1
        
        return stats


# Global error handler registry
_error_handlers: Dict[str, ErrorHandler] = {}


def get_error_handler(service_name: str) -> ErrorHandler:
    """Get or create error handler for a service."""
    if service_name not in _error_handlers:
        _error_handlers[service_name] = ErrorHandler(service_name)
    return _error_handlers[service_name]


def retry_with_backoff(retry_policy: Optional[RetryPolicy] = None,
                      error_handler: Optional[ErrorHandler] = None):
    """
    Decorator for automatic retry with exponential backoff.
    
    Args:
        retry_policy: Retry policy configuration
        error_handler: Error handler instance
    """
    if retry_policy is None:
        retry_policy = RetryPolicy()
    
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args, **kwargs):
            last_exception = None
            
            for attempt in range(retry_policy.max_attempts):
                try:
                    return func(*args, **kwargs)
                except Exception as e:
                    last_exception = e
                    
                    # Handle error
                    if error_handler:
                        error_handler.handle_error(e, context={"function": func.__name__}, retry_count=attempt)
                    
                    # Check if should retry
                    if attempt == retry_policy.max_attempts - 1 or not retry_policy.should_retry(e):
                        break
                    
                    # Wait before retry
                    delay = retry_policy.get_delay(attempt)
                    time.sleep(delay)
            
            # Re-raise the last exception
            raise last_exception
        
        return wrapper
    return decorator


def async_retry_with_backoff(retry_policy: Optional[RetryPolicy] = None,
                           error_handler: Optional[ErrorHandler] = None):
    """
    Decorator for automatic async retry with exponential backoff.
    
    Args:
        retry_policy: Retry policy configuration
        error_handler: Error handler instance
    """
    if retry_policy is None:
        retry_policy = RetryPolicy()
    
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args, **kwargs):
            last_exception = None
            
            for attempt in range(retry_policy.max_attempts):
                try:
                    return await func(*args, **kwargs)
                except Exception as e:
                    last_exception = e
                    
                    # Handle error
                    if error_handler:
                        error_handler.handle_error(e, context={"function": func.__name__}, retry_count=attempt)
                    
                    # Check if should retry
                    if attempt == retry_policy.max_attempts - 1 or not retry_policy.should_retry(e):
                        break
                    
                    # Wait before retry
                    delay = retry_policy.get_delay(attempt)
                    await asyncio.sleep(delay)
            
            # Re-raise the last exception
            raise last_exception
        
        return wrapper
    return decorator