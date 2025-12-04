"""
Metadata Processing Lambda for Video Stream Archiving System

This Lambda function extracts metadata from recorded videos, generates thumbnails,
and updates the database with processing results.
"""

import asyncio
import os
import subprocess
import tempfile
import json
from datetime import datetime, timedelta
from typing import Dict, Any, Optional, Tuple

from config_manager import ConfigManager
from utils.logger import get_logger, log_function_execution
from utils.s3_manager import S3Manager, StorageClass
from utils.eventbridge_manager import EventBridgeManager, EventType
from utils.dynamodb_manager import DynamoDBManager, VideoMetadata
from utils.error_handler import get_error_handler, async_retry_with_backoff


class MetadataProcessor:
    """
    Main metadata processing class that extracts video information,
    generates thumbnails, and updates metadata.
    """
    
    def __init__(self):
        """Initialize the metadata processor."""
        self.logger = get_logger("MetadataProcessor")
        self.error_handler = get_error_handler("MetadataProcessor")
        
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
        self.thumbnail_s3 = S3Manager(
            bucket_name=storage_config.thumbnail_bucket,
            region=self.config_manager.get('region')
        )
        
        # Processing settings
        self.max_concurrent_processing = self.config_manager.get('metadata_processing.max_concurrent_processing', 5)
        self.temp_dir = self.config_manager.get('metadata_processing.temp_dir', '/tmp')
        self.ffmpeg_path = self.config_manager.get('metadata_processing.ffmpeg_path', '/opt/ffmpeg/bin/ffmpeg')
        self.ffprobe_path = self.config_manager.get('metadata_processing.ffprobe_path', '/opt/ffmpeg/bin/ffprobe')
        
        # Thumbnail settings
        self.thumbnail_count = self.config_manager.get('metadata_processing.thumbnail_count', 3)
        self.thumbnail_width = self.config_manager.get('metadata_processing.thumbnail_width', 1280)
        self.thumbnail_height = self.config_manager.get('metadata_processing.thumbnail_height', 720)
        
        self.logger.info(
            "Metadata processor initialized",
            video_bucket=storage_config.video_bucket,
            thumbnail_bucket=storage_config.thumbnail_bucket,
            max_concurrent_processing=self.max_concurrent_processing,
            temp_dir=self.temp_dir,
            ffmpeg_path=self.ffmpeg_path,
            ffprobe_path=self.ffprobe_path
        )
    
    async def extract_video_metadata(self, video_file_path: str) -> Optional[Dict[str, Any]]:
        """
        Extract metadata from video file using FFprobe.
        
        Args:
            video_file_path: Path to video file
            
        Returns:
            Video metadata dictionary if successful, None otherwise
        """
        try:
            # Build FFprobe command
            cmd = [
                self.ffprobe_path,
                '-v', 'quiet',
                '-print_format', 'json',
                '-show_format',
                '-show_streams',
                video_file_path
            ]
            
            self.logger.debug(
                f"Extracting video metadata",
                file_path=video_file_path,
                cmd=' '.join(cmd)
            )
            
            # Run FFprobe
            process = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            
            stdout, stderr = await process.communicate()
            
            if process.returncode != 0:
                error_msg = stderr.decode('utf-8') if stderr else "Unknown error"
                
                self.logger.error(
                    f"Video metadata extraction failed",
                    file_path=video_file_path,
                    return_code=process.returncode,
                    error=error_msg
                )
                
                return None
            
            # Parse JSON output
            probe_data = json.loads(stdout.decode('utf-8'))
            
            # Extract relevant information
            metadata = self._parse_ffprobe_output(probe_data)
            
            self.logger.info(
                f"Video metadata extracted",
                file_path=video_file_path,
                duration_seconds=metadata.get('duration_seconds'),
                resolution=f"{metadata.get('width')}x{metadata.get('height')}",
                video_codec=metadata.get('video_codec'),
                audio_codec=metadata.get('audio_codec')
            )
            
            return metadata
        
        except Exception as e:
            self.error_handler.handle_error(
                e,
                context={
                    "operation": "extract_video_metadata",
                    "video_file_path": video_file_path
                }
            )
            return None
    
    def _parse_ffprobe_output(self, probe_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Parse FFprobe output to extract relevant metadata.
        
        Args:
            probe_data: FFprobe JSON output
            
        Returns:
            Parsed metadata dictionary
        """
        metadata = {}
        
        # Get format information
        format_info = probe_data.get('format', {})
        metadata['duration_seconds'] = float(format_info.get('duration', 0))
        metadata['file_size_bytes'] = int(format_info.get('size', 0))
        metadata['format'] = format_info.get('format_name', 'unknown')
        metadata['bitrate'] = int(format_info.get('bit_rate', 0))
        
        # Get stream information
        streams = probe_data.get('streams', [])
        
        for stream in streams:
            codec_type = stream.get('codec_type')
            
            if codec_type == 'video':
                metadata['video_codec'] = stream.get('codec_name', 'unknown')
                metadata['width'] = int(stream.get('width', 0))
                metadata['height'] = int(stream.get('height', 0))
                metadata['frame_rate'] = self._parse_frame_rate(stream.get('r_frame_rate', '0/1'))
                metadata['pixel_format'] = stream.get('pix_fmt', 'unknown')
                
            elif codec_type == 'audio':
                metadata['audio_codec'] = stream.get('codec_name', 'unknown')
                metadata['audio_sample_rate'] = int(stream.get('sample_rate', 0))
                metadata['audio_channels'] = int(stream.get('channels', 0))
                metadata['audio_bitrate'] = int(stream.get('bit_rate', 0))
        
        return metadata
    
    def _parse_frame_rate(self, frame_rate_str: str) -> float:
        """
        Parse frame rate string to float.
        
        Args:
            frame_rate_str: Frame rate string (e.g., "30/1")
            
        Returns:
            Frame rate as float
        """
        try:
            if '/' in frame_rate_str:
                numerator, denominator = frame_rate_str.split('/')
                return float(numerator) / float(denominator)
            else:
                return float(frame_rate_str)
        except:
            return 0.0
    
    async def generate_thumbnails(self, video_file_path: str, stream_id: str) -> Optional[list]:
        """
        Generate thumbnails from video file.
        
        Args:
            video_file_path: Path to video file
            stream_id: Stream ID for naming
            
        Returns:
            List of thumbnail file paths if successful, None otherwise
        """
        try:
            thumbnail_paths = []
            
            # Get video duration for thumbnail positioning
            metadata = await self.extract_video_metadata(video_file_path)
            if not metadata:
                return None
            
            duration = metadata.get('duration_seconds', 0)
            if duration <= 0:
                self.logger.warning(
                    f"Cannot generate thumbnails from zero-duration video",
                    file_path=video_file_path
                )
                return None
            
            # Generate thumbnails at different positions
            positions = [0.1, 0.5, 0.9]  # 10%, 50%, 90% of video
            
            for i, position in enumerate(positions):
                timestamp = duration * position
                
                # Create thumbnail file
                thumbnail_file = tempfile.NamedTemporaryFile(
                    suffix=f'_thumb_{i}.jpg',
                    dir=self.temp_dir,
                    delete=False
                )
                thumbnail_file.close()
                thumbnail_path = thumbnail_file.name
                
                # Build FFmpeg command for thumbnail generation
                cmd = [
                    self.ffmpeg_path,
                    '-i', video_file_path,
                    '-ss', str(timestamp),
                    '-vframes', '1',
                    '-vf', f'scale={self.thumbnail_width}:{self.thumbnail_height}',
                    '-y',  # Overwrite output file
                    thumbnail_path
                ]
                
                self.logger.debug(
                    f"Generating thumbnail",
                    file_path=video_file_path,
                    thumbnail_index=i,
                    timestamp=timestamp,
                    thumbnail_path=thumbnail_path
                )
                
                # Run FFmpeg
                process = await asyncio.create_subprocess_exec(
                    *cmd,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE
                )
                
                stdout, stderr = await process.communicate()
                
                if process.returncode == 0:
                    thumbnail_paths.append(thumbnail_path)
                else:
                    error_msg = stderr.decode('utf-8') if stderr else "Unknown error"
                    
                    self.logger.warning(
                        f"Thumbnail generation failed",
                        file_path=video_file_path,
                        thumbnail_index=i,
                        return_code=process.returncode,
                        error=error_msg
                    )
                    
                    # Clean up failed thumbnail
                    try:
                        os.remove(thumbnail_path)
                    except:
                        pass
            
            if thumbnail_paths:
                self.logger.info(
                    f"Thumbnails generated",
                    file_path=video_file_path,
                    count=len(thumbnail_paths)
                )
            
            return thumbnail_paths
        
        except Exception as e:
            self.error_handler.handle_error(
                e,
                context={
                    "operation": "generate_thumbnails",
                    "video_file_path": video_file_path,
                    "stream_id": stream_id
                }
            )
            return None
    
    async def upload_thumbnails(self, 
                             thumbnail_paths: list, 
                             platform: str, 
                             channel_id: str, 
                             stream_id: str) -> Optional[list]:
        """
        Upload thumbnails to S3.
        
        Args:
            thumbnail_paths: List of thumbnail file paths
            platform: Platform name
            channel_id: Channel ID
            stream_id: Stream ID
            
        Returns:
            List of S3 keys if successful, None otherwise
        """
        try:
            timestamp = datetime.utcnow().strftime('%Y/%m/%d')
            s3_keys = []
            
            for i, thumbnail_path in enumerate(thumbnail_paths):
                s3_key = f"thumbnails/{platform}/{channel_id}/{timestamp}/{stream_id}_thumb_{i}.jpg"
                
                # Upload thumbnail
                s3_object = self.thumbnail_s3.upload_file(
                    file_path=thumbnail_path,
                    s3_key=s3_key,
                    storage_class=StorageClass.STANDARD,
                    content_type='image/jpeg'
                )
                
                s3_keys.append(s3_key)
                
                self.logger.debug(
                    f"Thumbnail uploaded",
                    thumbnail_index=i,
                    s3_key=s3_key,
                    file_size=s3_object.size
                )
            
            self.logger.info(
                f"All thumbnails uploaded",
                platform=platform,
                channel_id=channel_id,
                stream_id=stream_id,
                count=len(s3_keys)
            )
            
            return s3_keys
        
        except Exception as e:
            self.error_handler.handle_error(
                e,
                context={
                    "operation": "upload_thumbnails",
                    "platform": platform,
                    "channel_id": channel_id,
                    "stream_id": stream_id
                }
            )
            return None
    
    async def process_video_metadata(self, 
                                platform: str,
                                channel_id: str,
                                stream_id: str,
                                video_s3_key: str) -> Dict[str, Any]:
        """
        Process video metadata and generate thumbnails.
        
        Args:
            platform: Platform name
            channel_id: Channel ID
            stream_id: Stream ID
            video_s3_key: S3 key of video file
            
        Returns:
            Processing result
        """
        try:
            # Download video file temporarily
            with tempfile.NamedTemporaryFile(suffix='.mp4', delete=False) as temp_file:
                temp_video_path = temp_file.name
            
            try:
                # Download video from S3
                self.logger.info(
                    f"Downloading video for metadata processing",
                    platform=platform,
                    channel_id=channel_id,
                    stream_id=stream_id,
                    video_s3_key=video_s3_key,
                    temp_path=temp_video_path
                )
                
                await self.video_s3.download_file(video_s3_key, temp_video_path)
                
                # Extract metadata
                metadata = await self.extract_video_metadata(temp_video_path)
                if not metadata:
                    return {
                        'status': 'error',
                        'message': 'Failed to extract video metadata'
                    }
                
                # Generate thumbnails
                thumbnail_paths = await self.generate_thumbnails(temp_video_path, stream_id)
                thumbnail_s3_keys = None
                
                if thumbnail_paths:
                    thumbnail_s3_keys = await self.upload_thumbnails(
                        thumbnail_paths, platform, channel_id, stream_id
                    )
                
                # Create video metadata record
                video_metadata = VideoMetadata(
                    platform=platform,
                    channel_id=channel_id,
                    stream_id=stream_id,
                    video_s3_key=video_s3_key,
                    duration_seconds=int(metadata.get('duration_seconds', 0)),
                    file_size_bytes=metadata.get('file_size_bytes', 0),
                    resolution_width=metadata.get('width', 0),
                    resolution_height=metadata.get('height', 0),
                    video_codec=metadata.get('video_codec', ''),
                    audio_codec=metadata.get('audio_codec', ''),
                    bitrate=metadata.get('bitrate'),
                    frame_rate=metadata.get('frame_rate'),
                    format=metadata.get('format', 'mp4'),
                    thumbnail_s3_key=thumbnail_s3_keys[0] if thumbnail_s3_keys else None
                )
                
                # Save to database
                await self.dynamodb.put_video_metadata(video_metadata)
                
                # Update stream record with thumbnail
                if thumbnail_s3_keys:
                    await self.dynamodb.update_stream_status(
                        platform=platform,
                        channel_id=channel_id,
                        stream_id=stream_id,
                        thumbnail_s3_key=thumbnail_s3_keys[0]
                    )
                
                # Publish completion event
                await self.eventbridge.publish_custom_event(
                    event_type=EventType.METADATA_PROCESSING_COMPLETED.value,
                    detail={
                        'platform': platform,
                        'channel_id': channel_id,
                        'stream_id': stream_id,
                        'video_s3_key': video_s3_key,
                        'duration_seconds': video_metadata.duration_seconds,
                        'resolution_width': video_metadata.resolution_width,
                        'resolution_height': video_metadata.resolution_height,
                        'video_codec': video_metadata.video_codec,
                        'audio_codec': video_metadata.audio_codec,
                        'thumbnail_count': len(thumbnail_s3_keys) if thumbnail_s3_keys else 0
                    }
                )
                
                self.logger.info(
                    f"Video metadata processing completed",
                    platform=platform,
                    channel_id=channel_id,
                    stream_id=stream_id,
                    video_s3_key=video_s3_key,
                    duration_seconds=video_metadata.duration_seconds,
                    thumbnail_count=len(thumbnail_s3_keys) if thumbnail_s3_keys else 0
                )
                
                return {
                    'status': 'success',
                    'message': 'Video metadata processing completed',
                    'metadata': video_metadata.to_dict()
                }
            
            finally:
                # Clean up temporary video file
                try:
                    os.remove(temp_video_path)
                except Exception as e:
                    self.logger.warning(
                        f"Failed to remove temporary video file",
                        file_path=temp_video_path,
                        error=str(e)
                    )
        
        except Exception as e:
            self.error_handler.handle_error(
                e,
                context={
                    "operation": "process_video_metadata",
                    "platform": platform,
                    "channel_id": channel_id,
                    "stream_id": stream_id,
                    "video_s3_key": video_s3_key
                }
            )
            
            return {
                'status': 'error',
                'message': str(e)
            }
    
    async def process_ingestion_event(self, event: Dict[str, Any]) -> Dict[str, Any]:
        """
        Process a video ingestion completed event.
        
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
            video_s3_key = detail.get('video_s3_key')
            
            if not all([platform, channel_id, stream_id, video_s3_key]):
                self.logger.warning(
                    f"Invalid ingestion event",
                    event=event
                )
                return {
                    'status': 'error',
                    'message': 'Invalid ingestion event data'
                }
            
            # Check if already processed
            existing_metadata = await self.dynamodb.get_video_metadata(platform, channel_id, stream_id)
            if existing_metadata:
                self.logger.info(
                    f"Video metadata already processed",
                    platform=platform,
                    channel_id=channel_id,
                    stream_id=stream_id,
                    video_s3_key=video_s3_key
                )
                return {
                    'status': 'skipped',
                    'message': 'Video metadata already processed'
                }
            
            # Process video metadata
            result = await self.process_video_metadata(
                platform, channel_id, stream_id, video_s3_key
            )
            
            return result
        
        except Exception as e:
            self.error_handler.handle_error(
                e,
                context={
                    "operation": "process_ingestion_event",
                    "event": event
                }
            )
            
            return {
                'status': 'error',
                'message': str(e)
            }


# Global processor instance
_processor = None


async def get_processor() -> MetadataProcessor:
    """Get or create global processor instance."""
    global _processor
    if _processor is None:
        _processor = MetadataProcessor()
    return _processor


@log_function_execution("metadata-processor")
async def lambda_handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """
    Lambda handler for metadata processing.
    
    Args:
        event: Lambda event data
        context: Lambda context
        
    Returns:
        Lambda response
    """
    try:
        # Get processor instance
        processor = await get_processor()
        
        # Process the event
        result = await processor.process_ingestion_event(event)
        
        status_code = 200 if result['status'] in ['success', 'skipped'] else 500
        
        return {
            'statusCode': status_code,
            'body': json.dumps(result),
            'headers': {
                'Content-Type': 'application/json'
            }
        }
    
    except Exception as e:
        logger = get_logger("MetadataProcessor")
        logger.log_error_with_context("lambda_handler", e)
        
        return {
            'statusCode': 500,
            'body': json.dumps({
                'status': 'error',
                'message': 'Metadata processing failed',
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
        processor = await get_processor()
        
        # Check configuration
        config_errors = processor.config_manager.validate_configuration()
        
        # Check FFmpeg/FFprobe availability
        ffmpeg_available = False
        ffprobe_available = False
        
        try:
            result = subprocess.run(
                [processor.ffmpeg_path, '-version'],
                capture_output=True,
                text=True,
                timeout=10
            )
            ffmpeg_available = result.returncode == 0
        except:
            pass
        
        try:
            result = subprocess.run(
                [processor.ffprobe_path, '-version'],
                capture_output=True,
                text=True,
                timeout=10
            )
            ffprobe_available = result.returncode == 0
        except:
            pass
        
        # Check temp directory
        temp_dir_accessible = os.path.exists(processor.temp_dir) and os.access(processor.temp_dir, os.W_OK)
        
        # Check S3 connectivity
        s3_accessible = False
        try:
            # Try to list objects (should be empty or succeed)
            processor.video_s3.list_objects(max_keys=1)
            s3_accessible = True
        except:
            pass
        
        health_status = {
            'status': 'healthy' if not config_errors and ffmpeg_available and ffprobe_available and temp_dir_accessible and s3_accessible else 'unhealthy',
            'timestamp': datetime.utcnow().isoformat(),
            'configuration_errors': config_errors,
            'ffmpeg_available': ffmpeg_available,
            'ffprobe_available': ffprobe_available,
            'temp_dir_accessible': temp_dir_accessible,
            's3_accessible': s3_accessible
        }
        
        return {
            'statusCode': 200 if health_status['status'] == 'healthy' else 503,
            'body': json.dumps(health_status),
            'headers': {
                'Content-Type': 'application/json'
            }
        }
    
    except Exception as e:
        logger = get_logger("MetadataProcessor")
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