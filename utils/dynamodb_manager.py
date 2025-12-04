"""
DynamoDB Manager Utility for Video Stream Archiving System

This module provides DynamoDB operations with batch processing,
conditional writes, and optimized queries for video metadata.
"""

import os
import boto3
import json
from datetime import datetime, timedelta
from typing import Dict, Any, Optional, List, Union, Callable
from dataclasses import dataclass, field, asdict
from enum import Enum
from botocore.exceptions import ClientError, BotoCoreError
from boto3.dynamodb.conditions import Key, Attr
from boto3.dynamodb.types import Decimal

from .logger import get_logger
from .error_handler import get_error_handler, retry_with_backoff


class ItemType(Enum):
    """DynamoDB item types for partitioning."""
    STREAM = "stream"
    CHANNEL = "channel"
    VIDEO = "video"
    METADATA = "metadata"
    THUMBNAIL = "thumbnail"


@dataclass
class StreamRecord:
    """Data class representing a stream record in DynamoDB."""
    platform: str
    channel_id: str
    stream_id: str
    title: str
    description: str
    status: str
    start_time: datetime
    end_time: Optional[datetime] = None
    viewer_count: Optional[int] = None
    language: Optional[str] = None
    tags: List[str] = field(default_factory=list)
    category: Optional[str] = None
    thumbnail_url: Optional[str] = None
    stream_url: Optional[str] = None
    video_s3_key: Optional[str] = None
    thumbnail_s3_key: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    created_at: datetime = field(default_factory=datetime.utcnow)
    updated_at: datetime = field(default_factory=datetime.utcnow)
    
    def to_dynamodb_item(self) -> Dict[str, Any]:
        """Convert to DynamoDB item format."""
        item = {
            'PK': f"STREAM#{self.platform}#{self.channel_id}",
            'SK': f"STREAM#{self.stream_id}",
            'GSI1PK': f"PLATFORM#{self.platform}",
            'GSI1SK': self.start_time.isoformat(),
            'GSI2PK': f"STATUS#{self.status}",
            'GSI2SK': self.start_time.isoformat(),
            'item_type': ItemType.STREAM.value,
            'platform': self.platform,
            'channel_id': self.channel_id,
            'stream_id': self.stream_id,
            'title': self.title,
            'description': self.description,
            'status': self.status,
            'start_time': self.start_time.isoformat(),
            'created_at': self.created_at.isoformat(),
            'updated_at': self.updated_at.isoformat()
        }
        
        # Add optional fields
        if self.end_time:
            item['end_time'] = self.end_time.isoformat()
        
        if self.viewer_count is not None:
            item['viewer_count'] = self.viewer_count
        
        if self.language:
            item['language'] = self.language
        
        if self.tags:
            item['tags'] = self.tags
        
        if self.category:
            item['category'] = self.category
        
        if self.thumbnail_url:
            item['thumbnail_url'] = self.thumbnail_url
        
        if self.stream_url:
            item['stream_url'] = self.stream_url
        
        if self.video_s3_key:
            item['video_s3_key'] = self.video_s3_key
        
        if self.thumbnail_s3_key:
            item['thumbnail_s3_key'] = self.thumbnail_s3_key
        
        if self.metadata:
            item['metadata'] = json.dumps(self.metadata)
        
        return item
    
    @classmethod
    def from_dynamodb_item(cls, item: Dict[str, Any]) -> 'StreamRecord':
        """Create from DynamoDB item."""
        # Parse datetime fields
        start_time = datetime.fromisoformat(item['start_time'])
        end_time = None
        if 'end_time' in item:
            end_time = datetime.fromisoformat(item['end_time'])
        
        created_at = datetime.fromisoformat(item['created_at'])
        updated_at = datetime.fromisoformat(item['updated_at'])
        
        # Parse metadata
        metadata = {}
        if 'metadata' in item:
            metadata = json.loads(item['metadata'])
        
        return cls(
            platform=item['platform'],
            channel_id=item['channel_id'],
            stream_id=item['stream_id'],
            title=item['title'],
            description=item['description'],
            status=item['status'],
            start_time=start_time,
            end_time=end_time,
            viewer_count=item.get('viewer_count'),
            language=item.get('language'),
            tags=item.get('tags', []),
            category=item.get('category'),
            thumbnail_url=item.get('thumbnail_url'),
            stream_url=item.get('stream_url'),
            video_s3_key=item.get('video_s3_key'),
            thumbnail_s3_key=item.get('thumbnail_s3_key'),
            metadata=metadata,
            created_at=created_at,
            updated_at=updated_at
        )


@dataclass
class VideoMetadata:
    """Data class representing video metadata in DynamoDB."""
    platform: str
    channel_id: str
    stream_id: str
    video_s3_key: str
    duration_seconds: int
    file_size_bytes: int
    resolution_width: int
    resolution_height: int
    video_codec: str
    audio_codec: str
    bitrate: Optional[int] = None
    frame_rate: Optional[float] = None
    format: str = "mp4"
    thumbnail_s3_key: Optional[str] = None
    preview_s3_key: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    created_at: datetime = field(default_factory=datetime.utcnow)
    updated_at: datetime = field(default_factory=datetime.utcnow)
    
    def to_dynamodb_item(self) -> Dict[str, Any]:
        """Convert to DynamoDB item format."""
        item = {
            'PK': f"VIDEO#{self.platform}#{self.channel_id}#{self.stream_id}",
            'SK': f"VIDEO#{self.video_s3_key}",
            'GSI1PK': f"PLATFORM#{self.platform}",
            'GSI1SK': self.created_at.isoformat(),
            'item_type': ItemType.VIDEO.value,
            'platform': self.platform,
            'channel_id': self.channel_id,
            'stream_id': self.stream_id,
            'video_s3_key': self.video_s3_key,
            'duration_seconds': self.duration_seconds,
            'file_size_bytes': self.file_size_bytes,
            'resolution_width': self.resolution_width,
            'resolution_height': self.resolution_height,
            'video_codec': self.video_codec,
            'audio_codec': self.audio_codec,
            'format': self.format,
            'created_at': self.created_at.isoformat(),
            'updated_at': self.updated_at.isoformat()
        }
        
        # Add optional fields
        if self.bitrate is not None:
            item['bitrate'] = self.bitrate
        
        if self.frame_rate is not None:
            item['frame_rate'] = self.frame_rate
        
        if self.thumbnail_s3_key:
            item['thumbnail_s3_key'] = self.thumbnail_s3_key
        
        if self.preview_s3_key:
            item['preview_s3_key'] = self.preview_s3_key
        
        if self.metadata:
            item['metadata'] = json.dumps(self.metadata)
        
        return item
    
    @classmethod
    def from_dynamodb_item(cls, item: Dict[str, Any]) -> 'VideoMetadata':
        """Create from DynamoDB item."""
        created_at = datetime.fromisoformat(item['created_at'])
        updated_at = datetime.fromisoformat(item['updated_at'])
        
        # Parse metadata
        metadata = {}
        if 'metadata' in item:
            metadata = json.loads(item['metadata'])
        
        return cls(
            platform=item['platform'],
            channel_id=item['channel_id'],
            stream_id=item['stream_id'],
            video_s3_key=item['video_s3_key'],
            duration_seconds=item['duration_seconds'],
            file_size_bytes=item['file_size_bytes'],
            resolution_width=item['resolution_width'],
            resolution_height=item['resolution_height'],
            video_codec=item['video_codec'],
            audio_codec=item['audio_codec'],
            bitrate=item.get('bitrate'),
            frame_rate=item.get('frame_rate'),
            format=item.get('format', 'mp4'),
            thumbnail_s3_key=item.get('thumbnail_s3_key'),
            preview_s3_key=item.get('preview_s3_key'),
            metadata=metadata,
            created_at=created_at,
            updated_at=updated_at
        )


class DynamoDBManager:
    """
    High-level DynamoDB manager with optimized operations for video metadata.
    """
    
    def __init__(self, table_name: str, region: Optional[str] = None):
        """
        Initialize DynamoDB manager.
        
        Args:
            table_name: DynamoDB table name
            region: AWS region
        """
        self.table_name = table_name
        self.region = region or os.environ.get('AWS_REGION', 'us-east-1')
        
        self.logger = get_logger("DynamoDBManager")
        self.error_handler = get_error_handler("DynamoDBManager")
        
        # Initialize DynamoDB resource and client
        self.dynamodb = boto3.resource('dynamodb', region_name=self.region)
        self.client = boto3.client('dynamodb', region_name=self.region)
        self.table = self.dynamodb.Table(table_name)
        
        # Batch operation settings
        self.max_batch_size = 25  # DynamoDB limit
        self.max_batch_write_bytes = 16 * 1024 * 1024  # 16MB limit
    
    @retry_with_backoff()
    def put_stream_record(self, stream_record: StreamRecord) -> None:
        """
        Put a stream record to DynamoDB.
        
        Args:
            stream_record: Stream record to save
        """
        try:
            item = stream_record.to_dynamodb_item()
            self.table.put_item(Item=item)
            
            self.logger.info(
                f"Saved stream record",
                platform=stream_record.platform,
                channel_id=stream_record.channel_id,
                stream_id=stream_record.stream_id,
                status=stream_record.status
            )
            
        except Exception as e:
            self.error_handler.handle_error(
                e,
                context={
                    "operation": "put_stream_record",
                    "platform": stream_record.platform,
                    "channel_id": stream_record.channel_id,
                    "stream_id": stream_record.stream_id
                }
            )
            raise
    
    @retry_with_backoff()
    def update_stream_status(self, 
                             platform: str, 
                             channel_id: str, 
                             stream_id: str, 
                             new_status: str,
                             end_time: Optional[datetime] = None,
                             video_s3_key: Optional[str] = None,
                             thumbnail_s3_key: Optional[str] = None) -> None:
        """
        Update stream status and related fields.
        
        Args:
            platform: Platform name
            channel_id: Channel ID
            stream_id: Stream ID
            new_status: New status value
            end_time: Stream end time (optional)
            video_s3_key: S3 key for recorded video (optional)
            thumbnail_s3_key: S3 key for thumbnail (optional)
        """
        try:
            key = {
                'PK': f"STREAM#{platform}#{channel_id}",
                'SK': f"STREAM#{stream_id}"
            }
            
            # Build update expression
            update_expressions = ["SET #status = :status", "#updated_at = :updated_at"]
            expression_names = {'#status': 'status', '#updated_at': 'updated_at'}
            expression_values = {
                ':status': new_status,
                ':updated_at': datetime.utcnow().isoformat()
            }
            
            # Add optional fields
            if end_time:
                update_expressions.append("#end_time = :end_time")
                expression_names['#end_time'] = 'end_time'
                expression_values[':end_time'] = end_time.isoformat()
            
            if video_s3_key:
                update_expressions.append("#video_s3_key = :video_s3_key")
                expression_names['#video_s3_key'] = 'video_s3_key'
                expression_values[':video_s3_key'] = video_s3_key
            
            if thumbnail_s3_key:
                update_expressions.append("#thumbnail_s3_key = :thumbnail_s3_key")
                expression_names['#thumbnail_s3_key'] = 'thumbnail_s3_key'
                expression_values[':thumbnail_s3_key'] = thumbnail_s3_key
            
            update_expression = ', '.join(update_expressions)
            
            self.table.update_item(
                Key=key,
                UpdateExpression=update_expression,
                ExpressionAttributeNames=expression_names,
                ExpressionAttributeValues=expression_values
            )
            
            self.logger.info(
                f"Updated stream status",
                platform=platform,
                channel_id=channel_id,
                stream_id=stream_id,
                new_status=new_status
            )
            
        except Exception as e:
            self.error_handler.handle_error(
                e,
                context={
                    "operation": "update_stream_status",
                    "platform": platform,
                    "channel_id": channel_id,
                    "stream_id": stream_id,
                    "new_status": new_status
                }
            )
            raise
    
    @retry_with_backoff()
    def get_stream_record(self, platform: str, channel_id: str, stream_id: str) -> Optional[StreamRecord]:
        """
        Get a stream record by key.
        
        Args:
            platform: Platform name
            channel_id: Channel ID
            stream_id: Stream ID
            
        Returns:
            StreamRecord if found, None otherwise
        """
        try:
            response = self.table.get_item(
                Key={
                    'PK': f"STREAM#{platform}#{channel_id}",
                    'SK': f"STREAM#{stream_id}"
                }
            )
            
            if 'Item' in response:
                return StreamRecord.from_dynamodb_item(response['Item'])
            
            return None
            
        except Exception as e:
            self.error_handler.handle_error(
                e,
                context={
                    "operation": "get_stream_record",
                    "platform": platform,
                    "channel_id": channel_id,
                    "stream_id": stream_id
                }
            )
            raise
    
    @retry_with_backoff()
    def query_streams_by_platform(self, 
                                  platform: str, 
                                  start_time: Optional[datetime] = None,
                                  end_time: Optional[datetime] = None,
                                  status: Optional[str] = None,
                                  limit: int = 100) -> List[StreamRecord]:
        """
        Query streams by platform with optional time range and status filter.
        
        Args:
            platform: Platform name
            start_time: Start time filter (optional)
            end_time: End time filter (optional)
            status: Status filter (optional)
            limit: Maximum number of results
            
        Returns:
            List of StreamRecord objects
        """
        try:
            # Build query parameters
            key_condition = Key('GSI1PK').eq(f"PLATFORM#{platform}")
            
            if start_time and end_time:
                key_condition = key_condition & Key('GSI1SK').between(
                    start_time.isoformat(),
                    end_time.isoformat()
                )
            elif start_time:
                key_condition = key_condition & Key('GSI1SK').gte(start_time.isoformat())
            elif end_time:
                key_condition = key_condition & Key('GSI1SK').lte(end_time.isoformat())
            
            # Build filter expression
            filter_expression = None
            if status:
                filter_expression = Attr('status').eq(status)
            
            # Execute query
            query_params = {
                'IndexName': 'GSI1',
                'KeyConditionExpression': key_condition,
                'Limit': limit
            }
            
            if filter_expression:
                query_params['FilterExpression'] = filter_expression
            
            response = self.table.query(**query_params)
            
            # Convert to StreamRecord objects
            streams = []
            for item in response.get('Items', []):
                if item.get('item_type') == ItemType.STREAM.value:
                    streams.append(StreamRecord.from_dynamodb_item(item))
            
            return streams
            
        except Exception as e:
            self.error_handler.handle_error(
                e,
                context={
                    "operation": "query_streams_by_platform",
                    "platform": platform,
                    "start_time": start_time.isoformat() if start_time else None,
                    "end_time": end_time.isoformat() if end_time else None,
                    "status": status
                }
            )
            raise
    
    @retry_with_backoff()
    def query_streams_by_status(self, 
                                status: str,
                                start_time: Optional[datetime] = None,
                                end_time: Optional[datetime] = None,
                                limit: int = 100) -> List[StreamRecord]:
        """
        Query streams by status with optional time range filter.
        
        Args:
            status: Status to filter by
            start_time: Start time filter (optional)
            end_time: End time filter (optional)
            limit: Maximum number of results
            
        Returns:
            List of StreamRecord objects
        """
        try:
            # Build query parameters
            key_condition = Key('GSI2PK').eq(f"STATUS#{status}")
            
            if start_time and end_time:
                key_condition = key_condition & Key('GSI2SK').between(
                    start_time.isoformat(),
                    end_time.isoformat()
                )
            elif start_time:
                key_condition = key_condition & Key('GSI2SK').gte(start_time.isoformat())
            elif end_time:
                key_condition = key_condition & Key('GSI2SK').lte(end_time.isoformat())
            
            # Execute query
            query_params = {
                'IndexName': 'GSI2',
                'KeyConditionExpression': key_condition,
                'Limit': limit
            }
            
            response = self.table.query(**query_params)
            
            # Convert to StreamRecord objects
            streams = []
            for item in response.get('Items', []):
                if item.get('item_type') == ItemType.STREAM.value:
                    streams.append(StreamRecord.from_dynamodb_item(item))
            
            return streams
            
        except Exception as e:
            self.error_handler.handle_error(
                e,
                context={
                    "operation": "query_streams_by_status",
                    "status": status,
                    "start_time": start_time.isoformat() if start_time else None,
                    "end_time": end_time.isoformat() if end_time else None
                }
            )
            raise
    
    @retry_with_backoff()
    def put_video_metadata(self, video_metadata: VideoMetadata) -> None:
        """
        Put video metadata to DynamoDB.
        
        Args:
            video_metadata: Video metadata to save
        """
        try:
            item = video_metadata.to_dynamodb_item()
            self.table.put_item(Item=item)
            
            self.logger.info(
                f"Saved video metadata",
                platform=video_metadata.platform,
                channel_id=video_metadata.channel_id,
                stream_id=video_metadata.stream_id,
                video_s3_key=video_metadata.video_s3_key
            )
            
        except Exception as e:
            self.error_handler.handle_error(
                e,
                context={
                    "operation": "put_video_metadata",
                    "platform": video_metadata.platform,
                    "channel_id": video_metadata.channel_id,
                    "stream_id": video_metadata.stream_id,
                    "video_s3_key": video_metadata.video_s3_key
                }
            )
            raise
    
    @retry_with_backoff()
    def get_video_metadata(self, platform: str, channel_id: str, stream_id: str) -> List[VideoMetadata]:
        """
        Get all video metadata for a stream.
        
        Args:
            platform: Platform name
            channel_id: Channel ID
            stream_id: Stream ID
            
        Returns:
            List of VideoMetadata objects
        """
        try:
            response = self.table.query(
                KeyConditionExpression=Key('PK').eq(f"VIDEO#{platform}#{channel_id}#{stream_id}")
            )
            
            videos = []
            for item in response.get('Items', []):
                if item.get('item_type') == ItemType.VIDEO.value:
                    videos.append(VideoMetadata.from_dynamodb_item(item))
            
            return videos
            
        except Exception as e:
            self.error_handler.handle_error(
                e,
                context={
                    "operation": "get_video_metadata",
                    "platform": platform,
                    "channel_id": channel_id,
                    "stream_id": stream_id
                }
            )
            raise
    
    @retry_with_backoff()
    def batch_write_streams(self, stream_records: List[StreamRecord]) -> None:
        """
        Batch write stream records to DynamoDB.
        
        Args:
            stream_records: List of stream records to write
        """
        try:
            # Process in batches
            for i in range(0, len(stream_records), self.max_batch_size):
                batch = stream_records[i:i + self.max_batch_size]
                
                with self.table.batch_writer() as batch_writer:
                    for record in batch:
                        item = record.to_dynamodb_item()
                        batch_writer.put_item(Item=item)
                
                self.logger.info(
                    f"Batch wrote stream records",
                    batch_size=len(batch),
                    batch_index=i // self.max_batch_size + 1
                )
            
        except Exception as e:
            self.error_handler.handle_error(
                e,
                context={
                    "operation": "batch_write_streams",
                    "record_count": len(stream_records)
                }
            )
            raise
    
    @retry_with_backoff()
    def delete_stream_record(self, platform: str, channel_id: str, stream_id: str) -> None:
        """
        Delete a stream record.
        
        Args:
            platform: Platform name
            channel_id: Channel ID
            stream_id: Stream ID
        """
        try:
            self.table.delete_item(
                Key={
                    'PK': f"STREAM#{platform}#{channel_id}",
                    'SK': f"STREAM#{stream_id}"
                }
            )
            
            self.logger.info(
                f"Deleted stream record",
                platform=platform,
                channel_id=channel_id,
                stream_id=stream_id
            )
            
        except Exception as e:
            self.error_handler.handle_error(
                e,
                context={
                    "operation": "delete_stream_record",
                    "platform": platform,
                    "channel_id": channel_id,
                    "stream_id": stream_id
                }
            )
            raise
    
    def get_table_stats(self) -> Dict[str, Any]:
        """
        Get table statistics.
        
        Returns:
            Dictionary with table statistics
        """
        try:
            # Get table description
            response = self.client.describe_table(TableName=self.table_name)
            table_info = response['Table']
            
            # Get item count and size
            item_count = table_info.get('ItemCount', 0)
            table_size_bytes = table_info.get('TableSizeBytes', 0)
            
            # Get stream info
            stream_spec = table_info.get('StreamSpecification')
            stream_status = stream_spec.get('StreamEnabled', False) if stream_spec else False
            
            return {
                'table_name': self.table_name,
                'item_count': item_count,
                'table_size_bytes': table_size_bytes,
                'table_size_mb': table_size_bytes / (1024 * 1024),
                'stream_enabled': stream_status,
                'status': table_info.get('TableStatus'),
                'creation_date': table_info.get('CreationDateTime'),
                'billing_mode': table_info.get('BillingModeSummary', {}).get('BillingMode', 'PAY_PER_REQUEST')
            }
            
        except Exception as e:
            self.error_handler.handle_error(
                e,
                context={
                    "operation": "get_table_stats"
                }
            )
            raise