"""
Integration tests for Lambda functions.

This module contains integration tests for the Lambda functions
to ensure they work correctly with AWS services.
"""

import pytest
import asyncio
import json
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import datetime, timedelta

from lambda.stream_detection.stream_detector import StreamDetector, lambda_handler
from lambda.video_ingestion.video_ingestor import VideoIngestor
from lambda.metadata_processing.metadata_processor import MetadataProcessor


class TestStreamDetector:
    """Integration tests for stream detection Lambda."""
    
    @pytest.fixture
    def mock_config(self):
        """Mock configuration for testing."""
        return {
            'platforms': {
                'youtube': {
                    'platform': 'youtube',
                    'api_key': 'test_api_key',
                    'rate_limit_per_minute': 100
                }
            },
            'channels': [
                {
                    'platform': 'youtube',
                    'channel_id': 'test_channel_id',
                    'channel_name': 'Test Channel',
                    'enabled': True,
                    'check_interval_minutes': 5
                }
            ],
            'database': {
                'table_name': 'test-table'
            },
            'stream_detection': {
                'max_concurrent_checks': 5,
                'interval_minutes': 5
            }
        }
    
    @pytest.fixture
    def stream_detector(self, mock_config):
        """Stream detector instance with mocked dependencies."""
        with patch('config_manager.ConfigManager') as mock_config_manager:
            mock_config_manager.return_value.get_enabled_channels.return_value = mock_config['channels']
            mock_config_manager.return_value.get_platform_config.return_value = mock_config['platforms']['youtube']
            mock_config_manager.return_value.get.return_value = mock_config['database']['table_name']
            mock_config_manager.return_value.get.return_value = mock_config['stream_detection']
            
            with patch('utils.dynamodb_manager.DynamoDBManager') as mock_dynamodb:
                with patch('utils.eventbridge_manager.EventBridgeManager') as mock_eventbridge:
                    return StreamDetector()
    
    @pytest.mark.asyncio
    async def test_check_all_channels_success(self, stream_detector):
        """Test checking all channels successfully."""
        # Mock successful stream detection
        mock_stream_info = MagicMock()
        mock_stream_info.status = MagicMock()
        mock_stream_info.status.value = 'live'
        
        with patch.object(stream_detector.adapters['youtube'], 'check_stream_status', new_callable=AsyncMock) as mock_check:
            mock_check.return_value = mock_stream_info
            
            with patch.object(stream_detector.dynamodb, 'put_stream_record', new_callable=AsyncMock) as mock_put:
                with patch.object(stream_detector.eventbridge, 'publish_stream_detected', new_callable=AsyncMock) as mock_publish:
                    
                    result = await stream_detector.check_all_channels()
                    
                    assert result['total_channels'] == 1
                    assert result['live_streams_detected'] == 1
                    assert result['errors'] == 0
    
    @pytest.mark.asyncio
    async def test_check_all_channels_with_errors(self, stream_detector):
        """Test checking channels with some errors."""
        # Mock stream detection with error
        with patch.object(stream_detector.adapters['youtube'], 'check_stream_status', new_callable=AsyncMock) as mock_check:
            mock_check.side_effect = Exception("API Error")
            
            result = await stream_detector.check_all_channels()
            
            assert result['total_channels'] == 1
            assert result['live_streams_detected'] == 0
            assert result['errors'] == 1
    
    @pytest.mark.asyncio
    async def test_lambda_handler_success(self, stream_detector):
        """Test Lambda handler with successful execution."""
        mock_event = {
            'source': 'aws.events',
            'detail-type': 'Scheduled Event'
        }
        
        with patch('lambda.stream_detection.stream_detector.get_detector', new_callable=AsyncMock) as mock_get_detector:
            mock_get_detector.return_value = stream_detector
            
            with patch.object(stream_detector, 'check_all_channels', new_callable=AsyncMock) as mock_check:
                mock_check.return_value = {
                    'total_channels': 1,
                    'live_streams_detected': 0,
                    'errors': 0
                }
                
                result = await lambda_handler(mock_event, MagicMock())
                
                assert result['statusCode'] == 200
                body = json.loads(result['body'])
                assert body['total_channels'] == 1
    
    @pytest.mark.asyncio
    async def test_lambda_handler_error(self, stream_detector):
        """Test Lambda handler with error."""
        mock_event = {
            'source': 'aws.events',
            'detail-type': 'Scheduled Event'
        }
        
        with patch('lambda.stream_detection.stream_detector.get_detector', new_callable=AsyncMock) as mock_get_detector:
            mock_get_detector.return_value = stream_detector
            
            with patch.object(stream_detector, 'check_all_channels', new_callable=AsyncMock) as mock_check:
                mock_check.side_effect = Exception("Test error")
                
                result = await lambda_handler(mock_event, MagicMock())
                
                assert result['statusCode'] == 500
                body = json.loads(result['body'])
                assert 'error' in body


class TestVideoIngestor:
    """Integration tests for video ingestion Lambda."""
    
    @pytest.fixture
    def mock_config(self):
        """Mock configuration for testing."""
        return {
            'platforms': {
                'youtube': {
                    'platform': 'youtube',
                    'api_key': 'test_api_key'
                }
            },
            'storage': {
                'video_bucket': 'test-video-bucket'
            },
            'database': {
                'table_name': 'test-table'
            },
            'video_ingestion': {
                'max_concurrent_recordings': 3,
                'max_duration_hours': 24,
                'temp_dir': '/tmp',
                'ffmpeg_path': '/opt/ffmpeg/bin/ffmpeg'
            }
        }
    
    @pytest.fixture
    def video_ingestor(self, mock_config):
        """Video ingestor instance with mocked dependencies."""
        with patch('config_manager.ConfigManager') as mock_config_manager:
            mock_config_manager.return_value.get_platform_config.return_value = mock_config['platforms']['youtube']
            mock_config_manager.return_value.get_storage_config.return_value = MagicMock()
            mock_config_manager.return_value.get.return_value = mock_config['database']['table_name']
            mock_config_manager.return_value.get.return_value = mock_config['video_ingestion']
            
            with patch('utils.s3_manager.S3Manager') as mock_s3:
                with patch('utils.dynamodb_manager.DynamoDBManager') as mock_dynamodb:
                    with patch('utils.eventbridge_manager.EventBridgeManager') as mock_eventbridge:
                        return VideoIngestor()
    
    @pytest.mark.asyncio
    async def test_process_stream_event_success(self, video_ingestor):
        """Test processing stream detected event successfully."""
        mock_event = {
            'detail': {
                'platform': 'youtube',
                'channel_id': 'test_channel',
                'stream_id': 'test_stream',
                'stream_title': 'Test Stream'
            }
        }
        
        # Mock successful recording
        with patch.object(video_ingestor, 'record_stream', new_callable=AsyncMock) as mock_record:
            mock_record.return_value = 'videos/test/video.mp4'
            
            with patch.object(video_ingestor.dynamodb, 'update_stream_status', new_callable=AsyncMock) as mock_update:
                with patch.object(video_ingestor.eventbridge, 'publish_video_ingestion_completed', new_callable=AsyncMock) as mock_publish:
                    
                    result = await video_ingestor.process_stream_event(mock_event)
                    
                    assert result['status'] == 'success'
                    assert result['s3_key'] == 'videos/test/video.mp4'
    
    @pytest.mark.asyncio
    async def test_process_stream_event_recording_failed(self, video_ingestor):
        """Test processing stream event when recording fails."""
        mock_event = {
            'detail': {
                'platform': 'youtube',
                'channel_id': 'test_channel',
                'stream_id': 'test_stream'
            }
        }
        
        # Mock failed recording
        with patch.object(video_ingestor, 'record_stream', new_callable=AsyncMock) as mock_record:
            mock_record.return_value = None
            
            result = await video_ingestor.process_stream_event(mock_event)
            
            assert result['status'] == 'error'
            assert 'message' in result
    
    @pytest.mark.asyncio
    async def test_record_stream_success(self, video_ingestor):
        """Test successful stream recording."""
        # Mock successful stream URL and file operations
        with patch.object(video_ingestor.adapters['youtube'], 'get_stream_url', new_callable=AsyncMock) as mock_url:
            mock_url.return_value = 'https://test-stream-url.com'
            
            with patch.object(video_ingestor, '_record_stream_to_file', new_callable=AsyncMock) as mock_record:
                mock_record.return_value = '/tmp/test_video.mp4'
                
                with patch.object(video_ingestor.video_s3, 'upload_file', new_callable=AsyncMock) as mock_upload:
                    mock_upload.return_value = MagicMock(size=1024)
                    
                    with patch.object(video_ingestor.dynamodb, 'update_stream_status', new_callable=AsyncMock) as mock_update:
                        with patch.object(video_ingestor.eventbridge, 'publish_video_ingestion_completed', new_callable=AsyncMock) as mock_publish:
                            
                            result = await video_ingestor.record_stream(
                                'youtube', 'test_channel', 'test_stream'
                            )
                            
                            assert result == 'videos/test/video.mp4'
                            mock_update.assert_called_once()
                            mock_publish.assert_called_once()


class TestMetadataProcessor:
    """Integration tests for metadata processing Lambda."""
    
    @pytest.fixture
    def mock_config(self):
        """Mock configuration for testing."""
        return {
            'storage': {
                'video_bucket': 'test-video-bucket',
                'thumbnail_bucket': 'test-thumbnail-bucket'
            },
            'database': {
                'table_name': 'test-table'
            },
            'metadata_processing': {
                'max_concurrent_processing': 3,
                'temp_dir': '/tmp',
                'ffmpeg_path': '/opt/ffmpeg/bin/ffmpeg',
                'ffprobe_path': '/opt/ffmpeg/bin/ffprobe',
                'thumbnail_count': 3,
                'thumbnail_width': 1280,
                'thumbnail_height': 720
            }
        }
    
    @pytest.fixture
    def metadata_processor(self, mock_config):
        """Metadata processor instance with mocked dependencies."""
        with patch('config_manager.ConfigManager') as mock_config_manager:
            mock_config_manager.return_value.get_storage_config.return_value = MagicMock()
            mock_config_manager.return_value.get.return_value = mock_config['database']['table_name']
            mock_config_manager.return_value.get.return_value = mock_config['metadata_processing']
            
            with patch('utils.s3_manager.S3Manager') as mock_s3:
                with patch('utils.dynamodb_manager.DynamoDBManager') as mock_dynamodb:
                    with patch('utils.eventbridge_manager.EventBridgeManager') as mock_eventbridge:
                        return MetadataProcessor()
    
    @pytest.mark.asyncio
    async def test_process_ingestion_event_success(self, metadata_processor):
        """Test processing ingestion completed event successfully."""
        mock_event = {
            'detail': {
                'platform': 'youtube',
                'channel_id': 'test_channel',
                'stream_id': 'test_stream',
                'video_s3_key': 'videos/test/video.mp4'
            }
        }
        
        # Mock successful metadata extraction and thumbnail generation
        mock_metadata = {
            'duration_seconds': 300,
            'width': 1920,
            'height': 1080,
            'video_codec': 'h264',
            'audio_codec': 'aac',
            'file_size_bytes': 1024000
        }
        
        with patch.object(metadata_processor, 'process_video_metadata', new_callable=AsyncMock) as mock_process:
            mock_process.return_value = {
                'status': 'success',
                'metadata': mock_metadata
            }
            
            result = await metadata_processor.process_ingestion_event(mock_event)
            
            assert result['status'] == 'success'
            assert 'metadata' in result
    
    @pytest.mark.asyncio
    async def test_process_video_metadata_success(self, metadata_processor):
        """Test successful video metadata processing."""
        mock_video_metadata = {
            'duration_seconds': 300,
            'width': 1920,
            'height': 1080,
            'video_codec': 'h264',
            'audio_codec': 'aac',
            'file_size_bytes': 1024000
        }
        
        with patch.object(metadata_processor, 'extract_video_metadata', new_callable=AsyncMock) as mock_extract:
            mock_extract.return_value = mock_video_metadata
            
            with patch.object(metadata_processor, 'generate_thumbnails', new_callable=AsyncMock) as mock_thumbnails:
                mock_thumbnails.return_value = ['/tmp/thumb1.jpg', '/tmp/thumb2.jpg']
                
                with patch.object(metadata_processor, 'upload_thumbnails', new_callable=AsyncMock) as mock_upload:
                    mock_upload.return_value = ['thumbnails/thumb1.jpg', 'thumbnails/thumb2.jpg']
                    
                    with patch.object(metadata_processor.dynamodb, 'put_video_metadata', new_callable=AsyncMock) as mock_put:
                        with patch.object(metadata_processor.eventbridge, 'publish_custom_event', new_callable=AsyncMock) as mock_publish:
                            
                            result = await metadata_processor.process_video_metadata(
                                'youtube', 'test_channel', 'test_stream', 'videos/test/video.mp4'
                            )
                            
                            assert result['status'] == 'success'
                            mock_put.assert_called_once()
                            mock_publish.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_extract_video_metadata_success(self, metadata_processor):
        """Test successful video metadata extraction."""
        mock_ffprobe_output = {
            'format': {
                'duration': '300.0',
                'size': '1024000',
                'format_name': 'mp4'
            },
            'streams': [
                {
                    'codec_type': 'video',
                    'codec_name': 'h264',
                    'width': 1920,
                    'height': 1080,
                    'r_frame_rate': '30/1'
                },
                {
                    'codec_type': 'audio',
                    'codec_name': 'aac',
                    'sample_rate': '48000',
                    'channels': 2
                }
            ]
        }
        
        with patch.object(metadata_processor, '_parse_ffprobe_output') as mock_parse:
            mock_parse.return_value = {
                'duration_seconds': 300.0,
                'file_size_bytes': 1024000,
                'format': 'mp4',
                'video_codec': 'h264',
                'audio_codec': 'aac',
                'width': 1920,
                'height': 1080,
                'frame_rate': 30.0
            }
            
            with patch('asyncio.create_subprocess_exec', new_callable=AsyncMock) as mock_subprocess:
                mock_process = MagicMock()
                mock_process.communicate.return_value = (json.dumps(mock_ffprobe_output).encode(), b'')
                mock_process.returncode = 0
                mock_subprocess.return_value = mock_process
                
                result = await metadata_processor.extract_video_metadata('/tmp/test_video.mp4')
                
                assert result is not None
                assert result['duration_seconds'] == 300.0
                assert result['video_codec'] == 'h264'
                assert result['audio_codec'] == 'aac'
    
    @pytest.mark.asyncio
    async def test_generate_thumbnails_success(self, metadata_processor):
        """Test successful thumbnail generation."""
        mock_metadata = {
            'duration_seconds': 300.0
        }
        
        with patch.object(metadata_processor, 'extract_video_metadata', new_callable=AsyncMock) as mock_extract:
            mock_extract.return_value = mock_metadata
            
            with patch('asyncio.create_subprocess_exec', new_callable=AsyncMock) as mock_subprocess:
                mock_process = MagicMock()
                mock_process.returncode = 0
                mock_subprocess.return_value = mock_process
                
                with patch('tempfile.NamedTemporaryFile') as mock_temp:
                    mock_temp.return_value.name = '/tmp/test_thumb.jpg'
                    mock_temp.return_value.close = MagicMock()
                    
                    result = await metadata_processor.generate_thumbnails(
                        '/tmp/test_video.mp4', 'test_stream'
                    )
                    
                    assert result is not None
                    assert len(result) == 3  # Default thumbnail count


class TestEndToEndWorkflow:
    """End-to-end integration tests for the complete workflow."""
    
    @pytest.mark.asyncio
    async def test_complete_stream_workflow(self):
        """Test complete workflow from stream detection to metadata processing."""
        # This would test the entire workflow:
        # 1. Stream detection finds live stream
        # 2. Event is published to EventBridge
        # 3. Video ingestion starts recording
        # 4. Video ingestion completes and uploads to S3
        # 5. Metadata processing extracts information and generates thumbnails
        # 6. All data is stored in DynamoDB
        
        # For this test, we'll mock the external dependencies
        # and verify the flow works correctly
        
        # Mock EventBridge event
        stream_detected_event = {
            'detail': {
                'platform': 'youtube',
                'channel_id': 'test_channel',
                'stream_id': 'test_stream',
                'stream_title': 'Test Stream'
            }
        }
        
        # Verify each step in sequence
        with patch('config_manager.ConfigManager') as mock_config:
            # Mock configuration
            mock_config.return_value.get_platform_config.return_value = {
                'platform': 'youtube',
                'api_key': 'test_key'
            }
            mock_config.return_value.get_storage_config.return_value = MagicMock()
            mock_config.return_value.get.return_value = 'test-table'
            mock_config.return_value.get.return_value = {}
            
            # Test stream detection
            with patch('lambda.stream_detection.stream_detector.StreamDetector') as mock_detector:
                detector_instance = MagicMock()
                mock_detector.return_value = detector_instance
                
                with patch.object(detector_instance, 'check_all_channels', new_callable=AsyncMock) as mock_check:
                    mock_check.return_value = {
                        'total_channels': 1,
                        'live_streams_detected': 1,
                        'errors': 0
                    }
                    
                    # Test video ingestion
                    with patch('lambda.video_ingestion.video_ingestor.VideoIngestor') as mock_ingestor:
                        ingestor_instance = MagicMock()
                        mock_ingestor.return_value = ingestor_instance
                        
                        with patch.object(ingestor_instance, 'process_stream_event', new_callable=AsyncMock) as mock_process:
                            mock_process.return_value = {
                                'status': 'success',
                                's3_key': 'videos/test/video.mp4'
                            }
                            
                            # Test metadata processing
                            with patch('lambda.metadata_processing.metadata_processor.MetadataProcessor') as mock_processor:
                                processor_instance = MagicMock()
                                mock_processor.return_value = processor_instance
                                
                                with patch.object(processor_instance, 'process_ingestion_event', new_callable=AsyncMock) as mock_meta_process:
                                    mock_meta_process.return_value = {
                                        'status': 'success',
                                        'metadata': {
                                            'duration_seconds': 300,
                                            'width': 1920,
                                            'height': 1080
                                        }
                                    }
                                    
                                    # Execute the workflow
                                    from lambda.stream_detection.stream_detector import lambda_handler as stream_handler
                                    from lambda.video_ingestion.video_ingestor import lambda_handler as ingest_handler
                                    from lambda.metadata_processing.metadata_processor import lambda_handler as meta_handler
                                    
                                    # Step 1: Stream detection
                                    result1 = await stream_handler(stream_detected_event, MagicMock())
                                    assert result1['statusCode'] == 200
                                    
                                    # Step 2: Video ingestion
                                    result2 = await ingest_handler(stream_detected_event, MagicMock())
                                    assert result2['statusCode'] == 200
                                    
                                    # Step 3: Metadata processing
                                    result3 = await meta_handler(stream_detected_event, MagicMock())
                                    assert result3['statusCode'] == 200
                                    
                                    # Verify all mocks were called
                                    mock_check.assert_called_once()
                                    mock_process.assert_called_once()
                                    mock_meta_process.assert_called_once()