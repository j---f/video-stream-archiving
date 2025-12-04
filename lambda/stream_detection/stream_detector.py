"""
Stream Detection Lambda for Video Stream Archiving System

This Lambda function periodically checks configured channels for live streams
and publishes events when streams are detected.
"""

import asyncio
import json
import os
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional

from adapters.base_adapter import StreamStatus
from adapters.youtube_adapter import YouTubeAdapter
from adapters.twitch_adapter import TwitchAdapter
from adapters.facebook_adapter import FacebookAdapter
from adapters.instagram_adapter import InstagramAdapter
from config_manager import ConfigManager, ChannelConfig
from utils.logger import get_logger, log_function_execution
from utils.eventbridge_manager import EventBridgeManager, EventType
from utils.dynamodb_manager import DynamoDBManager, StreamRecord
from utils.error_handler import get_error_handler, async_retry_with_backoff


class StreamDetector:
    """
    Main stream detection class that coordinates checking channels
    and publishing events for detected streams.
    """
    
    def __init__(self):
        """Initialize the stream detector."""
        self.logger = get_logger("StreamDetector")
        self.error_handler = get_error_handler("StreamDetector")
        
        # Initialize configuration manager
        self.config_manager = ConfigManager()
        
        # Initialize services
        self.eventbridge = EventBridgeManager()
        self.dynamodb = DynamoDBManager(
            table_name=self.config_manager.get('database.table_name')
        )
        
        # Initialize platform adapters
        self.adapters = self._initialize_adapters()
        
        # Detection settings
        self.max_concurrent_checks = self.config_manager.get('stream_detection.max_concurrent_checks', 10)
        self.detection_interval_minutes = self.config_manager.get('stream_detection.interval_minutes', 5)
        
        self.logger.info(
            "Stream detector initialized",
            platforms=list(self.adapters.keys()),
            max_concurrent_checks=self.max_concurrent_checks,
            detection_interval_minutes=self.detection_interval_minutes
        )
    
    def _initialize_adapters(self) -> Dict[str, Any]:
        """Initialize platform adapters based on configuration."""
        adapters = {}
        
        # YouTube adapter
        youtube_config = self.config_manager.get_platform_config('youtube')
        if youtube_config:
            adapters['youtube'] = YouTubeAdapter(youtube_config.to_dict())
            self.logger.info("YouTube adapter initialized")
        
        # Twitch adapter
        twitch_config = self.config_manager.get_platform_config('twitch')
        if twitch_config:
            adapters['twitch'] = TwitchAdapter(twitch_config.to_dict())
            self.logger.info("Twitch adapter initialized")
        
        # Facebook adapter
        facebook_config = self.config_manager.get_platform_config('facebook')
        if facebook_config:
            adapters['facebook'] = FacebookAdapter(facebook_config.to_dict())
            self.logger.info("Facebook adapter initialized")
        
        # Instagram adapter
        instagram_config = self.config_manager.get_platform_config('instagram')
        if instagram_config:
            adapters['instagram'] = InstagramAdapter(instagram_config.to_dict())
            self.logger.info("Instagram adapter initialized")
        
        return adapters
    
    async def check_channel_stream(self, channel_config: ChannelConfig) -> Optional[StreamRecord]:
        """
        Check if a specific channel is live streaming.
        
        Args:
            channel_config: Channel configuration
            
        Returns:
            StreamRecord if live, None otherwise
        """
        try:
            adapter = self.adapters.get(channel_config.platform)
            if not adapter:
                self.logger.warning(
                    f"No adapter found for platform",
                    platform=channel_config.platform
                )
                return None
            
            # Get current stream status
            stream_info = await adapter.check_stream_status(channel_config.channel_id)
            
            if stream_info.status == StreamStatus.LIVE:
                # Check if we already have this stream recorded
                existing_stream = await self.dynamodb.get_stream_record(
                    stream_info.platform,
                    stream_info.channel_id,
                    stream_info.stream_id
                )
                
                if existing_stream and existing_stream.status == 'live':
                    # Stream already recorded and still live
                    self.logger.debug(
                        f"Stream already recorded",
                        platform=stream_info.platform,
                        channel_id=stream_info.channel_id,
                        stream_id=stream_info.stream_id
                    )
                    return existing_stream
                
                # Create new stream record
                stream_record = StreamRecord(
                    platform=stream_info.platform,
                    channel_id=stream_info.channel_id,
                    channel_name=stream_info.channel_name,
                    stream_id=stream_info.stream_id,
                    title=stream_info.stream_title,
                    description=stream_info.stream_description,
                    status='live',
                    start_time=stream_info.start_time,
                    viewer_count=stream_info.viewer_count,
                    language=stream_info.language,
                    tags=stream_info.tags or [],
                    category=stream_info.category,
                    thumbnail_url=stream_info.thumbnail_url,
                    stream_url=stream_info.stream_url
                )
                
                # Save to database
                await self.dynamodb.put_stream_record(stream_record)
                
                # Publish stream detected event
                await self.eventbridge.publish_stream_detected(
                    platform=stream_info.platform,
                    channel_id=stream_info.channel_id,
                    channel_name=stream_info.channel_name,
                    stream_id=stream_info.stream_id,
                    stream_title=stream_info.stream_title,
                    stream_description=stream_info.stream_description,
                    stream_url=stream_info.stream_url,
                    thumbnail_url=stream_info.thumbnail_url,
                    viewer_count=stream_info.viewer_count,
                    language=stream_info.language,
                    tags=stream_info.tags,
                    category=stream_info.category
                )
                
                self.logger.info(
                    f"Live stream detected and recorded",
                    platform=stream_info.platform,
                    channel_id=stream_info.channel_id,
                    channel_name=stream_info.channel_name,
                    stream_id=stream_info.stream_id,
                    title=stream_info.stream_title
                )
                
                return stream_record
            
            else:
                # Check for streams that might have ended
                await self._check_for_ended_streams(channel_config.platform, channel_config.channel_id)
                
                return None
        
        except Exception as e:
            self.error_handler.handle_error(
                e,
                context={
                    "operation": "check_channel_stream",
                    "platform": channel_config.platform,
                    "channel_id": channel_config.channel_id
                }
            )
            return None
    
    async def _check_for_ended_streams(self, platform: str, channel_id: str) -> None:
        """
        Check for streams that may have ended and update their status.
        
        Args:
            platform: Platform name
            channel_id: Channel ID
        """
        try:
            # Get recent live streams for this channel
            recent_streams = await self.dynamodb.query_streams_by_platform(
                platform=platform,
                start_time=datetime.utcnow() - timedelta(hours=24),
                status='live'
            )
            
            adapter = self.adapters.get(platform)
            if not adapter:
                return
            
            for stream in recent_streams:
                if stream.channel_id != channel_id:
                    continue
                
                # Check current status of this stream
                current_status = await adapter.check_stream_status(channel_id)
                
                if current_status.status != StreamStatus.LIVE:
                    # Stream has ended
                    await self.dynamodb.update_stream_status(
                        platform=stream.platform,
                        channel_id=stream.channel_id,
                        stream_id=stream.stream_id,
                        new_status='ended',
                        end_time=datetime.utcnow()
                    )
                    
                    # Publish stream ended event
                    await self.eventbridge.publish_custom_event(
                        event_type=EventType.STREAM_ENDED.value,
                        detail={
                            'platform': stream.platform,
                            'channel_id': stream.channel_id,
                            'channel_name': stream.channel_name,
                            'stream_id': stream.stream_id,
                            'title': stream.title,
                            'start_time': stream.start_time.isoformat(),
                            'end_time': datetime.utcnow().isoformat()
                        }
                    )
                    
                    self.logger.info(
                        f"Stream ended",
                        platform=stream.platform,
                        channel_id=stream.channel_id,
                        stream_id=stream.stream_id
                    )
        
        except Exception as e:
            self.error_handler.handle_error(
                e,
                context={
                    "operation": "check_for_ended_streams",
                    "platform": platform,
                    "channel_id": channel_id
                }
            )
    
    async def check_all_channels(self) -> Dict[str, Any]:
        """
        Check all configured channels for live streams.
        
        Returns:
            Summary of detection results
        """
        try:
            # Get enabled channels
            enabled_channels = self.config_manager.get_enabled_channels()
            
            if not enabled_channels:
                self.logger.warning("No enabled channels configured")
                return {
                    'total_channels': 0,
                    'live_streams_detected': 0,
                    'errors': 0
                }
            
            # Check channels concurrently with rate limiting
            semaphore = asyncio.Semaphore(self.max_concurrent_checks)
            
            async def check_with_semaphore(channel_config):
                async with semaphore:
                    return await self.check_channel_stream(channel_config)
            
            # Execute checks
            tasks = [check_with_semaphore(channel) for channel_config in enabled_channels]
            results = await asyncio.gather(*tasks, return_exceptions=True)
            
            # Process results
            live_streams = []
            errors = 0
            
            for result in results:
                if isinstance(result, Exception):
                    errors += 1
                    self.logger.error(f"Error checking channel: {str(result)}")
                elif result is not None:
                    live_streams.append(result)
            
            summary = {
                'total_channels': len(enabled_channels),
                'live_streams_detected': len(live_streams),
                'errors': errors,
                'detection_time': datetime.utcnow().isoformat()
            }
            
            self.logger.info(
                f"Stream detection completed",
                **summary
            )
            
            return summary
        
        except Exception as e:
            self.error_handler.handle_error(
                e,
                context={"operation": "check_all_channels"}
            )
            raise
    
    async def cleanup_adapters(self) -> None:
        """Clean up adapter resources."""
        for adapter in self.adapters.values():
            try:
                if hasattr(adapter, 'close'):
                    await adapter.close()
            except Exception as e:
                self.logger.warning(f"Error closing adapter: {str(e)}")


# Global detector instance
_detector = None


async def get_detector() -> StreamDetector:
    """Get or create global detector instance."""
    global _detector
    if _detector is None:
        _detector = StreamDetector()
    return _detector


@log_function_execution("stream-detector")
async def lambda_handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """
    Lambda handler for stream detection.
    
    Args:
        event: Lambda event data
        context: Lambda context
        
    Returns:
        Lambda response
    """
    try:
        # Get detector instance
        detector = await get_detector()
        
        # Check all channels for live streams
        results = await detector.check_all_channels()
        
        # Clean up resources
        await detector.cleanup_adapters()
        
        return {
            'statusCode': 200,
            'body': json.dumps(results),
            'headers': {
                'Content-Type': 'application/json'
            }
        }
    
    except Exception as e:
        logger = get_logger("StreamDetector")
        logger.log_error_with_context("lambda_handler", e)
        
        return {
            'statusCode': 500,
            'body': json.dumps({
                'error': str(e),
                'message': 'Stream detection failed'
            }),
            'headers': {
                'Content-Type': 'application/json'
            }
        }


# Health check handler
async def health_check(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """
    Health check endpoint for monitoring.
    
    Args:
        event: Lambda event data
        context: Lambda context
        
    Returns:
        Health check response
    """
    try:
        detector = await get_detector()
        
        # Check configuration
        config_errors = detector.config_manager.validate_configuration()
        
        # Check adapters
        adapter_status = {}
        for platform, adapter in detector.adapters.items():
            try:
                rate_limit_info = adapter.get_rate_limit_info()
                adapter_status[platform] = {
                    'status': 'healthy',
                    'rate_limited': adapter.is_rate_limited(),
                    'rate_limit_info': rate_limit_info
                }
            except Exception as e:
                adapter_status[platform] = {
                    'status': 'unhealthy',
                    'error': str(e)
                }
        
        health_status = {
            'status': 'healthy' if not config_errors else 'unhealthy',
            'timestamp': datetime.utcnow().isoformat(),
            'configuration_errors': config_errors,
            'adapter_status': adapter_status,
            'enabled_channels_count': len(detector.config_manager.get_enabled_channels())
        }
        
        return {
            'statusCode': 200 if not config_errors else 503,
            'body': json.dumps(health_status),
            'headers': {
                'Content-Type': 'application/json'
            }
        }
    
    except Exception as e:
        logger = get_logger("StreamDetector")
        logger.log_error_with_context("health_check", e)
        
        return {
            'statusCode': 503,
            'body': json.dumps({
                'status': 'unhealthy',
                'error': str(e),
                'timestamp': datetime.utcnow().isoformat()
            }),
            'headers': {
                'Content-Type': 'application/json'
            }
        }


# Main entry point for Lambda
def handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """
    Main Lambda handler that routes to appropriate function.
    
    Args:
        event: Lambda event data
        context: Lambda context
        
    Returns:
        Lambda response
    """
    # Determine which function to call based on event
    if event.get('health_check') or event.get('path') == '/health':
        return asyncio.run(health_check(event, context))
    else:
        return asyncio.run(lambda_handler(event, context))