"""
Video Ingestion Lambda for Video Stream Archiving System

This Lambda function records live streams to S3 with chunked uploads,
progress tracking, and error handling.
"""

import asyncio
import os
import subprocess
import tempfile
import json
from datetime import datetime, timedelta
from typing import Dict, Any, Optional, Callable

from adapters.base_adapter import StreamStatus
from adapters.youtube_adapter import YouTubeAdapter
from adapters.twitch_adapter import TwitchAdapter
from adapters.facebook_adapter import FacebookAdapter
from adapters.instagram_adapter import InstagramAdapter
from config_manager import ConfigManager
from utils.logger import get_logger, log_function_execution
from utils.s3_manager import S3Manager, StorageClass, UploadProgress
from utils.eventbridge_manager import EventBridgeManager, EventType
from utils.dynamodb_manager import DynamoDBManager, StreamRecord
from utils.error_handler import get_error_handler, async_retry_with_backoff


class VideoIngestor:
    """
    Main video ingestion class that coordinates recording live streams
    and uploading them to S3.
    """
    
    def __init__(self):
        """Initialize the video ingestor."""
        self.logger = get_logger("VideoIngestor")
        self.error_handler = get_error_handler("VideoIngestor")
        
        # Initialize configuration manager
        self.config_manager = ConfigManager()
        
        # Initialize services
        self.eventbridge = EventBridgeManager()
        self.dynamodb = DynamoDBManager(
            table_name=self.config_manager.get('database.table_name')
        )
        
        # Initialize S3 managers
        storage_config = self.config_manager.get_storage_config()
        self.video_s3 = S3Manager(
            bucket_name=storage_config.video_bucket,
            region=self.config_manager.get('region')
        )
        
        # Initialize platform adapters
        self.adapters = self._initialize_adapters()
        
        # Ingestion settings
        self.max_concurrent_recordings = self.config_manager.get('video_ingestion.max_concurrent_recordings', 5)
        self.max_recording_duration_hours = self.config_manager.get('video_ingestion.max_duration_hours', 24)
        self.temp_dir = self.config_manager.get('video_ingestion.temp_dir', '/tmp')
        self.ffmpeg_path = self.config_manager.get('video_ingestion.ffmpeg_path', '/opt/ffmpeg/bin/ffmpeg')
        
        self.logger.info(
            "Video ingestor initialized",
            platforms=list(self.adapters.keys()),
            max_concurrent_recordings=self.max_concurrent_recordings,
            max_duration_hours=self.max_recording_duration_hours,
            temp_dir=self.temp_dir,
            ffmpeg_path=self.ffmpeg_path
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
    
    async def record_stream(self, 
                          platform: str, 
                          channel_id: str, 
                          stream_id: str,
                          quality: str = "best") -> Optional[str]:
        """
        Record a live stream to S3.
        
        Args:
            platform: Platform name
            channel_id: Channel ID
            stream_id: Stream ID
            quality: Video quality
            
        Returns:
            S3 key of recorded video if successful, None otherwise
        """
        try:
            adapter = self.adapters.get(platform)
            if not adapter:
                self.logger.warning(
                    f"No adapter found for platform",
                    platform=platform
                )
                return None
            
            # Get stream URL
            stream_url = await adapter.get_stream_url(stream_id, quality)
            if not stream_url:
                self.logger.error(
                    f"Failed to get stream URL",
                    platform=platform,
                    channel_id=channel_id,
                    stream_id=stream_id
                )
                return None
            
            # Generate S3 key
            timestamp = datetime.utcnow().strftime('%Y/%m/%d')
            s3_key = f"videos/{platform}/{channel_id}/{timestamp}/{stream_id}.mp4"
            
            # Record stream
            temp_file_path = await self._record_stream_to_file(
                stream_url, stream_id, quality
            )
            
            if not temp_file_path:
                return None
            
            try:
                # Upload to S3 with progress tracking
                def progress_callback(progress: UploadProgress):
                    self.logger.debug(
                        f"Upload progress",
                        platform=platform,
                        stream_id=stream_id,
                        percentage=f"{progress.percentage:.2f}%",
                        bytes_uploaded=progress.bytes_uploaded,
                        total_bytes=progress.total_bytes
                    )
                
                s3_object = self.video_s3.upload_file(
                    file_path=temp_file_path,
                    s3_key=s3_key,
                    storage_class=StorageClass.INTELLIGENT_TIERING,
                    content_type='video/mp4',
                    metadata={
                        'platform': platform,
                        'channel_id': channel_id,
                        'stream_id': stream_id,
                        'quality': quality,
                        'recorded_at': datetime.utcnow().isoformat()
                    },
                    progress_callback=progress_callback
                )
                
                # Update stream record with S3 key
                await self.dynamodb.update_stream_status(
                    platform=platform,
                    channel_id=channel_id,
                    stream_id=stream_id,
                    new_status='recording_completed',
                    video_s3_key=s3_key
                )
                
                # Publish completion event
                await self.eventbridge.publish_video_ingestion_completed(
                    platform=platform,
                    channel_id=channel_id,
                    stream_id=stream_id,
                    video_s3_key=s3_key,
                    video_s3_bucket=self.video_s3.bucket_name,
                    file_size_bytes=s3_object.size,
                    duration_seconds=0,  # Will be updated by metadata processing
                    resolution_width=0,    # Will be updated by metadata processing
                    resolution_height=0,   # Will be updated by metadata processing
                    video_codec='h264',    # Default, will be updated by metadata processing
                    audio_codec='aac',      # Default, will be updated by metadata processing
                    format='mp4',
                    ingestion_start_time=datetime.utcnow(),
                    ingestion_end_time=datetime.utcnow()
                )
                
                self.logger.info(
                    f"Stream recording completed",
                    platform=platform,
                    channel_id=channel_id,
                    stream_id=stream_id,
                    s3_key=s3_key,
                    file_size_bytes=s3_object.size
                )
                
                return s3_key
            
            finally:
                # Clean up temporary file
                try:
                    os.remove(temp_file_path)
                except Exception as e:
                    self.logger.warning(
                        f"Failed to remove temporary file",
                        file_path=temp_file_path,
                        error=str(e)
                    )
        
        except Exception as e:
            self.error_handler.handle_error(
                e,
                context={
                    "operation": "record_stream",
                    "platform": platform,
                    "channel_id": channel_id,
                    "stream_id": stream_id
                }
            )
            
            # Update stream status with error
            try:
                await self.dynamodb.update_stream_status(
                    platform=platform,
                    channel_id=channel_id,
                    stream_id=stream_id,
                    new_status='recording_failed'
                )
            except:
                pass  # Don't let status update error mask original error
            
            return None
    
    async def _record_stream_to_file(self, 
                                   stream_url: str, 
                                   stream_id: str, 
                                   quality: str) -> Optional[str]:
        """
        Record stream to temporary file using FFmpeg.
        
        Args:
            stream_url: Stream URL
            stream_id: Stream ID
            quality: Video quality
            
        Returns:
            Path to recorded file if successful, None otherwise
        """
        try:
            # Create temporary file
            temp_file = tempfile.NamedTemporaryFile(
                suffix='.mp4',
                dir=self.temp_dir,
                delete=False
            )
            temp_file.close()
            temp_file_path = temp_file.name
            
            # Build FFmpeg command
            # Note: This is a simplified example. In production, you'd want to:
            # 1. Use yt-dlp or streamlink for better stream handling
            # 2. Add proper error handling and retry logic
            # 3. Implement proper quality selection
            # 4. Add monitoring and health checks
            
            cmd = [
                self.ffmpeg_path,
                '-i', stream_url,
                '-c:v', 'libx264',
                '-preset', 'medium',
                '-c:a', 'aac',
                '-b:a', '128k',
                '-movflags', '+faststart',
                '-f', 'mp4',
                '-y',  # Overwrite output file
                temp_file_path
            ]
            
            self.logger.info(
                f"Starting stream recording",
                stream_id=stream_id,
                stream_url=stream_url,
                temp_file=temp_file_path,
                cmd=' '.join(cmd)
            )
            
            # Start recording process
            process = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            
            # Monitor process
            start_time = datetime.utcnow()
            timeout_seconds = self.max_recording_duration_hours * 3600
            
            try:
                stdout, stderr = await asyncio.wait_for(
                    process.communicate(),
                    timeout=timeout_seconds
                )
                
                if process.returncode == 0:
                    duration = (datetime.utcnow() - start_time).total_seconds()
                    
                    self.logger.info(
                        f"Stream recording completed",
                        stream_id=stream_id,
                        duration_seconds=duration,
                        file_size=os.path.getsize(temp_file_path)
                    )
                    
                    return temp_file_path
                else:
                    error_msg = stderr.decode('utf-8') if stderr else "Unknown error"
                    
                    self.logger.error(
                        f"Stream recording failed",
                        stream_id=stream_id,
                        return_code=process.returncode,
                        error=error_msg
                    )
                    
                    return None
            
            except asyncio.TimeoutError:
                # Recording timed out, terminate process
                process.terminate()
                await process.wait()
                
                self.logger.warning(
                    f"Stream recording timed out",
                    stream_id=stream_id,
                    timeout_seconds=timeout_seconds
                )
                
                # Check if we got a partial recording
                if os.path.exists(temp_file_path) and os.path.getsize(temp_file_path) > 0:
                    return temp_file_path
                
                return None
        
        except Exception as e:
            self.error_handler.handle_error(
                e,
                context={
                    "operation": "_record_stream_to_file",
                    "stream_id": stream_id,
                    "stream_url": stream_url
                }
            )
            return None
    
    async def process_stream_event(self, event: Dict[str, Any]) -> Dict[str, Any]:
        """
        Process a stream detected event and start recording.
        
        Args:
            event: EventBridge event data
            
        Returns:
            Processing result
        """
        try:
            detail = event.get('detail', {})
            
            platform = detail.get('platform')
            channel_id = detail.get('channel_id')
            stream_id = detail.get('stream_id')
            
            if not all([platform, channel_id, stream_id]):
                self.logger.warning(
                    f"Invalid stream event",
                    event=event
                )
                return {
                    'status': 'error',
                    'message': 'Invalid stream event data'
                }
            
            # Check if already recording
            existing_stream = await self.dynamodb.get_stream_record(
                platform, channel_id, stream_id
            )
            
            if existing_stream and existing_stream.status in ['recording', 'recording_completed']:
                self.logger.info(
                    f"Stream already being processed",
                    platform=platform,
                    channel_id=channel_id,
                    stream_id=stream_id,
                    status=existing_stream.status
                )
                return {
                    'status': 'skipped',
                    'message': 'Stream already being processed'
                }
            
            # Update stream status to recording
            await self.dynamodb.update_stream_status(
                platform=platform,
                channel_id=channel_id,
                stream_id=stream_id,
                new_status='recording'
            )
            
            # Start recording
            s3_key = await self.record_stream(platform, channel_id, stream_id)
            
            if s3_key:
                return {
                    'status': 'success',
                    'message': 'Stream recording completed',
                    's3_key': s3_key
                }
            else:
                return {
                    'status': 'error',
                    'message': 'Stream recording failed'
                }
        
        except Exception as e:
            self.error_handler.handle_error(
                e,
                context={
                    "operation": "process_stream_event",
                    "event": event
                }
            )
            
            return {
                'status': 'error',
                'message': str(e)
            }
    
    async def cleanup_adapters(self) -> None:
        """Clean up adapter resources."""
        for adapter in self.adapters.values():
            try:
                if hasattr(adapter, 'close'):
                    await adapter.close()
            except Exception as e:
                self.logger.warning(f"Error closing adapter: {str(e)}")


# Global ingestor instance
_ingestor = None


async def get_ingestor() -> VideoIngestor:
    """Get or create global ingestor instance."""
    global _ingestor
    if _ingestor is None:
        _ingestor = VideoIngestor()
    return _ingestor


@log_function_execution("video-ingestor")
async def lambda_handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """
    Lambda handler for video ingestion.
    
    Args:
        event: Lambda event data
        context: Lambda context
        
    Returns:
        Lambda response
    """
    try:
        # Get ingestor instance
        ingestor = await get_ingestor()
        
        # Process the event
        result = await ingestor.process_stream_event(event)
        
        # Clean up resources
        await ingestor.cleanup_adapters()
        
        status_code = 200 if result['status'] == 'success' else 500
        
        return {
            'statusCode': status_code,
            'body': json.dumps(result),
            'headers': {
                'Content-Type': 'application/json'
            }
        }
    
    except Exception as e:
        logger = get_logger("VideoIngestor")
        logger.log_error_with_context("lambda_handler", e)
        
        return {
            'statusCode': 500,
            'body': json.dumps({
                'status': 'error',
                'message': 'Video ingestion failed',
                'error': str(e)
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
        ingestor = await get_ingestor()
        
        # Check configuration
        config_errors = ingestor.config_manager.validate_configuration()
        
        # Check FFmpeg availability
        ffmpeg_available = False
        try:
            result = subprocess.run(
                [ingestor.ffmpeg_path, '-version'],
                capture_output=True,
                text=True,
                timeout=10
            )
            ffmpeg_available = result.returncode == 0
        except:
            pass
        
        # Check temp directory
        temp_dir_accessible = os.path.exists(ingestor.temp_dir) and os.access(ingestor.temp_dir, os.W_OK)
        
        # Check adapters
        adapter_status = {}
        for platform, adapter in ingestor.adapters.items():
            try:
                adapter_status[platform] = {
                    'status': 'healthy',
                    'rate_limited': adapter.is_rate_limited()
                }
            except Exception as e:
                adapter_status[platform] = {
                    'status': 'unhealthy',
                    'error': str(e)
                }
        
        health_status = {
            'status': 'healthy' if not config_errors and ffmpeg_available and temp_dir_accessible else 'unhealthy',
            'timestamp': datetime.utcnow().isoformat(),
            'configuration_errors': config_errors,
            'ffmpeg_available': ffmpeg_available,
            'temp_dir_accessible': temp_dir_accessible,
            'adapter_status': adapter_status
        }
        
        return {
            'statusCode': 200 if health_status['status'] == 'healthy' else 503,
            'body': json.dumps(health_status),
            'headers': {
                'Content-Type': 'application/json'
            }
        }
    
    except Exception as e:
        logger = get_logger("VideoIngestor")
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