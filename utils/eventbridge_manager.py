"""
EventBridge Manager Utility for Video Stream Archiving System

This module provides EventBridge operations for event publishing,
custom event buses, and event routing between Lambda functions.
"""

import os
import boto3
import json
import uuid
from datetime import datetime
from typing import Dict, Any, Optional, List, Union
from dataclasses import dataclass, field
from enum import Enum
from botocore.exceptions import ClientError, BotoCoreError

from .logger import get_logger
from .error_handler import get_error_handler, retry_with_backoff


class EventType(Enum):
    """Standard event types for the video archiving system."""
    STREAM_DETECTED = "stream.detected"
    STREAM_STARTED = "stream.started"
    STREAM_ENDED = "stream.ended"
    STREAM_FAILED = "stream.failed"
    VIDEO_INGESTION_STARTED = "video.ingestion.started"
    VIDEO_INGESTION_COMPLETED = "video.ingestion.completed"
    VIDEO_INGESTION_FAILED = "video.ingestion.failed"
    METADATA_PROCESSING_STARTED = "metadata.processing.started"
    METADATA_PROCESSING_COMPLETED = "metadata.processing.completed"
    METADATA_PROCESSING_FAILED = "metadata.processing.failed"
    THUMBNAIL_GENERATED = "thumbnail.generated"
    STORAGE_TIER_CHANGED = "storage.tier.changed"
    ERROR_OCCURRED = "error.occurred"
    HEALTH_CHECK = "health.check"


@dataclass
class EventDetail:
    """Base event detail structure."""
    event_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    timestamp: datetime = field(default_factory=datetime.utcnow)
    source: str = "video.archiving.system"
    region: str = field(default_factory=lambda: os.environ.get('AWS_REGION', 'us-east-1'))
    environment: str = field(default_factory=lambda: os.environ.get('ENVIRONMENT', 'development'))
    correlation_id: Optional[str] = None
    version: str = "1.0"
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for EventBridge."""
        return {
            'event_id': self.event_id,
            'timestamp': self.timestamp.isoformat(),
            'source': self.source,
            'region': self.region,
            'environment': self.environment,
            'correlation_id': self.correlation_id,
            'version': self.version
        }


@dataclass
class StreamDetectedEvent(EventDetail):
    """Event for stream detection."""
    platform: str = ""
    channel_id: str = ""
    channel_name: str = ""
    stream_id: str = ""
    stream_title: str = ""
    stream_description: str = ""
    stream_url: str = ""
    thumbnail_url: str = ""
    viewer_count: Optional[int] = None
    language: Optional[str] = None
    tags: List[str] = field(default_factory=list)
    category: Optional[str] = None
    detection_time: datetime = field(default_factory=datetime.utcnow)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for EventBridge."""
        base_dict = super().to_dict()
        base_dict.update({
            'platform': self.platform,
            'channel_id': self.channel_id,
            'channel_name': self.channel_name,
            'stream_id': self.stream_id,
            'stream_title': self.stream_title,
            'stream_description': self.stream_description,
            'stream_url': self.stream_url,
            'thumbnail_url': self.thumbnail_url,
            'viewer_count': self.viewer_count,
            'language': self.language,
            'tags': self.tags,
            'category': self.category,
            'detection_time': self.detection_time.isoformat()
        })
        return base_dict


@dataclass
class VideoIngestionCompletedEvent(EventDetail):
    """Event for completed video ingestion."""
    platform: str = ""
    channel_id: str = ""
    stream_id: str = ""
    video_s3_key: str = ""
    video_s3_bucket: str = ""
    file_size_bytes: int = 0
    duration_seconds: int = 0
    resolution_width: int = 0
    resolution_height: int = 0
    video_codec: str = ""
    audio_codec: str = ""
    format: str = ""
    ingestion_start_time: datetime = field(default_factory=datetime.utcnow)
    ingestion_end_time: datetime = field(default_factory=datetime.utcnow)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for EventBridge."""
        base_dict = super().to_dict()
        base_dict.update({
            'platform': self.platform,
            'channel_id': self.channel_id,
            'stream_id': self.stream_id,
            'video_s3_key': self.video_s3_key,
            'video_s3_bucket': self.video_s3_bucket,
            'file_size_bytes': self.file_size_bytes,
            'duration_seconds': self.duration_seconds,
            'resolution_width': self.resolution_width,
            'resolution_height': self.resolution_height,
            'video_codec': self.video_codec,
            'audio_codec': self.audio_codec,
            'format': self.format,
            'ingestion_start_time': self.ingestion_start_time.isoformat(),
            'ingestion_end_time': self.ingestion_end_time.isoformat()
        })
        return base_dict


@dataclass
class ErrorEvent(EventDetail):
    """Event for error reporting."""
    error_type: str = ""
    error_message: str = ""
    error_category: str = ""
    error_severity: str = ""
    operation: str = ""
    component: str = ""
    stack_trace: Optional[str] = None
    context: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for EventBridge."""
        base_dict = super().to_dict()
        base_dict.update({
            'error_type': self.error_type,
            'error_message': self.error_message,
            'error_category': self.error_category,
            'error_severity': self.error_severity,
            'operation': self.operation,
            'component': self.component,
            'stack_trace': self.stack_trace,
            'context': self.context
        })
        return base_dict


class EventBridgeManager:
    """
    High-level EventBridge manager for publishing and managing events.
    """
    
    def __init__(self, 
                 event_bus_name: Optional[str] = None,
                 region: Optional[str] = None):
        """
        Initialize EventBridge manager.
        
        Args:
            event_bus_name: Custom event bus name (defaults to 'default')
            region: AWS region
        """
        self.event_bus_name = event_bus_name or os.environ.get('EVENT_BUS_NAME', 'default')
        self.region = region or os.environ.get('AWS_REGION', 'us-east-1')
        
        self.logger = get_logger("EventBridgeManager")
        self.error_handler = get_error_handler("EventBridgeManager")
        
        # Initialize EventBridge client
        self.events_client = boto3.client('events', region_name=self.region)
        
        # Source identifier for events
        self.source = os.environ.get('SERVICE_NAME', 'video.archiving.system')
    
    @retry_with_backoff()
    def publish_event(self, 
                     event_type: EventType,
                     detail: EventDetail,
                     source: Optional[str] = None) -> str:
        """
        Publish an event to EventBridge.
        
        Args:
            event_type: Type of event
            detail: Event detail object
            source: Event source (overrides default)
            
        Returns:
            Event ID
        """
        try:
            # Prepare event entry
            entry = {
                'Source': source or self.source,
                'DetailType': event_type.value,
                'Detail': json.dumps(detail.to_dict()),
                'EventBusName': self.event_bus_name
            }
            
            # Add time if not provided
            if 'Time' not in entry:
                entry['Time'] = detail.timestamp
            
            # Publish event
            response = self.events_client.put_events(Entries=[entry])
            
            if response.get('FailedEntryCount', 0) > 0:
                failed_entry = response['Entries'][0]
                error_msg = failed_entry.get('ErrorMessage', 'Unknown error')
                raise Exception(f"Event publishing failed: {error_msg}")
            
            event_id = response['Entries'][0]['EventId']
            
            self.logger.info(
                f"Published event",
                event_type=event_type.value,
                event_id=event_id,
                source=entry['Source'],
                event_bus=self.event_bus_name
            )
            
            return event_id
            
        except Exception as e:
            self.error_handler.handle_error(
                e,
                context={
                    "operation": "publish_event",
                    "event_type": event_type.value,
                    "event_bus": self.event_bus_name
                }
            )
            raise
    
    @retry_with_backoff()
    def publish_stream_detected(self, 
                                platform: str,
                                channel_id: str,
                                channel_name: str,
                                stream_id: str,
                                stream_title: str,
                                stream_description: str,
                                stream_url: str,
                                thumbnail_url: str = "",
                                viewer_count: Optional[int] = None,
                                language: Optional[str] = None,
                                tags: Optional[List[str]] = None,
                                category: Optional[str] = None,
                                correlation_id: Optional[str] = None) -> str:
        """
        Publish a stream detected event.
        
        Args:
            platform: Platform name
            channel_id: Channel ID
            channel_name: Channel name
            stream_id: Stream ID
            stream_title: Stream title
            stream_description: Stream description
            stream_url: Stream URL
            thumbnail_url: Thumbnail URL
            viewer_count: Current viewer count
            language: Stream language
            tags: Stream tags
            category: Stream category
            correlation_id: Correlation ID for tracing
            
        Returns:
            Event ID
        """
        event = StreamDetectedEvent(
            platform=platform,
            channel_id=channel_id,
            channel_name=channel_name,
            stream_id=stream_id,
            stream_title=stream_title,
            stream_description=stream_description,
            stream_url=stream_url,
            thumbnail_url=thumbnail_url,
            viewer_count=viewer_count,
            language=language,
            tags=tags or [],
            category=category,
            correlation_id=correlation_id
        )
        
        return self.publish_event(EventType.STREAM_DETECTED, event)
    
    @retry_with_backoff()
    def publish_video_ingestion_completed(self,
                                         platform: str,
                                         channel_id: str,
                                         stream_id: str,
                                         video_s3_key: str,
                                         video_s3_bucket: str,
                                         file_size_bytes: int,
                                         duration_seconds: int,
                                         resolution_width: int,
                                         resolution_height: int,
                                         video_codec: str,
                                         audio_codec: str,
                                         format: str,
                                         ingestion_start_time: datetime,
                                         ingestion_end_time: datetime,
                                         correlation_id: Optional[str] = None) -> str:
        """
        Publish a video ingestion completed event.
        
        Args:
            platform: Platform name
            channel_id: Channel ID
            stream_id: Stream ID
            video_s3_key: Video S3 key
            video_s3_bucket: Video S3 bucket
            file_size_bytes: File size in bytes
            duration_seconds: Video duration in seconds
            resolution_width: Video width
            resolution_height: Video height
            video_codec: Video codec
            audio_codec: Audio codec
            format: Video format
            ingestion_start_time: Ingestion start time
            ingestion_end_time: Ingestion end time
            correlation_id: Correlation ID for tracing
            
        Returns:
            Event ID
        """
        event = VideoIngestionCompletedEvent(
            platform=platform,
            channel_id=channel_id,
            stream_id=stream_id,
            video_s3_key=video_s3_key,
            video_s3_bucket=video_s3_bucket,
            file_size_bytes=file_size_bytes,
            duration_seconds=duration_seconds,
            resolution_width=resolution_width,
            resolution_height=resolution_height,
            video_codec=video_codec,
            audio_codec=audio_codec,
            format=format,
            ingestion_start_time=ingestion_start_time,
            ingestion_end_time=ingestion_end_time,
            correlation_id=correlation_id
        )
        
        return self.publish_event(EventType.VIDEO_INGESTION_COMPLETED, event)
    
    @retry_with_backoff()
    def publish_error(self,
                     error_type: str,
                     error_message: str,
                     error_category: str,
                     error_severity: str,
                     operation: str,
                     component: str,
                     stack_trace: Optional[str] = None,
                     context: Optional[Dict[str, Any]] = None,
                     correlation_id: Optional[str] = None) -> str:
        """
        Publish an error event.
        
        Args:
            error_type: Type of error
            error_message: Error message
            error_category: Error category
            error_severity: Error severity
            operation: Operation that failed
            component: Component that failed
            stack_trace: Stack trace
            context: Additional context
            correlation_id: Correlation ID for tracing
            
        Returns:
            Event ID
        """
        event = ErrorEvent(
            error_type=error_type,
            error_message=error_message,
            error_category=error_category,
            error_severity=error_severity,
            operation=operation,
            component=component,
            stack_trace=stack_trace,
            context=context or {},
            correlation_id=correlation_id
        )
        
        return self.publish_event(EventType.ERROR_OCCURRED, event)
    
    @retry_with_backoff()
    def publish_custom_event(self,
                           event_type: str,
                           detail: Dict[str, Any],
                           source: Optional[str] = None,
                           correlation_id: Optional[str] = None) -> str:
        """
        Publish a custom event with arbitrary detail.
        
        Args:
            event_type: Custom event type
            detail: Event detail dictionary
            source: Event source
            correlation_id: Correlation ID for tracing
            
        Returns:
            Event ID
        """
        # Create base event detail
        base_detail = EventDetail(
            source=source or self.source,
            correlation_id=correlation_id
        )
        
        # Merge with custom detail
        merged_detail = base_detail.to_dict()
        merged_detail.update(detail)
        
        # Prepare event entry
        entry = {
            'Source': source or self.source,
            'DetailType': event_type,
            'Detail': json.dumps(merged_detail),
            'EventBusName': self.event_bus_name,
            'Time': datetime.utcnow()
        }
        
        # Publish event
        response = self.events_client.put_events(Entries=[entry])
        
        if response.get('FailedEntryCount', 0) > 0:
            failed_entry = response['Entries'][0]
            error_msg = failed_entry.get('ErrorMessage', 'Unknown error')
            raise Exception(f"Custom event publishing failed: {error_msg}")
        
        event_id = response['Entries'][0]['EventId']
        
        self.logger.info(
            f"Published custom event",
            event_type=event_type,
            event_id=event_id,
            source=entry['Source'],
            event_bus=self.event_bus_name
        )
        
        return event_id
    
    @retry_with_backoff()
    def create_event_rule(self,
                         rule_name: str,
                         event_pattern: Dict[str, Any],
                         schedule_expression: Optional[str] = None,
                         description: Optional[str] = None,
                         state: str = 'ENABLED') -> str:
        """
        Create an EventBridge rule.
        
        Args:
            rule_name: Rule name
            event_pattern: Event pattern for matching
            schedule_expression: Schedule expression (optional)
            description: Rule description
            state: Rule state (ENABLED or DISABLED)
            
        Returns:
            Rule ARN
        """
        try:
            rule_params = {
                'Name': rule_name,
                'EventPattern': json.dumps(event_pattern),
                'State': state
            }
            
            if schedule_expression:
                rule_params['ScheduleExpression'] = schedule_expression
            
            if description:
                rule_params['Description'] = description
            
            response = self.events_client.put_rule(**rule_params)
            
            self.logger.info(
                f"Created event rule",
                rule_name=rule_name,
                rule_arn=response['RuleArn'],
                state=state
            )
            
            return response['RuleArn']
            
        except Exception as e:
            self.error_handler.handle_error(
                e,
                context={
                    "operation": "create_event_rule",
                    "rule_name": rule_name
                }
            )
            raise
    
    @retry_with_backoff()
    def add_target_to_rule(self,
                           rule_name: str,
                           target_arn: str,
                           target_id: Optional[str] = None,
                           input_transformer: Optional[Dict[str, Any]] = None,
                           retry_policy: Optional[Dict[str, Any]] = None,
                           dead_letter_config: Optional[Dict[str, Any]] = None) -> None:
        """
        Add a target to an EventBridge rule.
        
        Args:
            rule_name: Rule name
            target_arn: Target ARN
            target_id: Target ID (auto-generated if not provided)
            input_transformer: Input transformer configuration
            retry_policy: Retry policy configuration
            dead_letter_config: Dead letter queue configuration
        """
        try:
            target_params = {
                'Arn': target_arn,
                'Id': target_id or f"target-{uuid.uuid4().hex[:8]}"
            }
            
            if input_transformer:
                target_params['InputTransformer'] = input_transformer
            
            if retry_policy:
                target_params['RetryPolicy'] = retry_policy
            
            if dead_letter_config:
                target_params['DeadLetterConfig'] = dead_letter_config
            
            self.events_client.put_targets(
                Rule=rule_name,
                Targets=[target_params]
            )
            
            self.logger.info(
                f"Added target to rule",
                rule_name=rule_name,
                target_arn=target_arn,
                target_id=target_params['Id']
            )
            
        except Exception as e:
            self.error_handler.handle_error(
                e,
                context={
                    "operation": "add_target_to_rule",
                    "rule_name": rule_name,
                    "target_arn": target_arn
                }
            )
            raise
    
    @retry_with_backoff()
    def remove_target_from_rule(self, rule_name: str, target_id: str) -> None:
        """
        Remove a target from an EventBridge rule.
        
        Args:
            rule_name: Rule name
            target_id: Target ID
        """
        try:
            self.events_client.remove_targets(
                Rule=rule_name,
                Ids=[target_id]
            )
            
            self.logger.info(
                f"Removed target from rule",
                rule_name=rule_name,
                target_id=target_id
            )
            
        except Exception as e:
            self.error_handler.handle_error(
                e,
                context={
                    "operation": "remove_target_from_rule",
                    "rule_name": rule_name,
                    "target_id": target_id
                }
            )
            raise
    
    @retry_with_backoff()
    def delete_rule(self, rule_name: str, force: bool = False) -> None:
        """
        Delete an EventBridge rule.
        
        Args:
            rule_name: Rule name
            force: Force deletion even if targets exist
        """
        try:
            self.events_client.delete_rule(
                Name=rule_name,
                Force=force
            )
            
            self.logger.info(
                f"Deleted event rule",
                rule_name=rule_name,
                force=force
            )
            
        except Exception as e:
            self.error_handler.handle_error(
                e,
                context={
                    "operation": "delete_rule",
                    "rule_name": rule_name
                }
            )
            raise
    
    def create_stream_pattern(self, 
                            platform: Optional[str] = None,
                            event_type: Optional[str] = None,
                            source: Optional[str] = None) -> Dict[str, Any]:
        """
        Create an event pattern for stream events.
        
        Args:
            platform: Platform filter (optional)
            event_type: Event type filter (optional)
            source: Source filter (optional)
            
        Returns:
            Event pattern dictionary
        """
        pattern = {
            'source': [source or self.source]
        }
        
        if event_type:
            pattern['detail-type'] = [event_type]
        
        if platform:
            pattern['detail'] = {'platform': [platform]}
        
        return pattern
    
    def create_error_pattern(self, 
                           component: Optional[str] = None,
                           severity: Optional[str] = None,
                           source: Optional[str] = None) -> Dict[str, Any]:
        """
        Create an event pattern for error events.
        
        Args:
            component: Component filter (optional)
            severity: Severity filter (optional)
            source: Source filter (optional)
            
        Returns:
            Event pattern dictionary
        """
        pattern = {
            'source': [source or self.source],
            'detail-type': [EventType.ERROR_OCCURRED.value]
        }
        
        detail_filters = {}
        if component:
            detail_filters['component'] = [component]
        
        if severity:
            detail_filters['error_severity'] = [severity]
        
        if detail_filters:
            pattern['detail'] = detail_filters
        
        return pattern