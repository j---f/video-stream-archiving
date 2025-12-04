"""
Unit tests for utility modules.

This module contains unit tests for S3, DynamoDB, EventBridge,
Logger, and Error Handler utilities.
"""

import pytest
import asyncio
import json
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import datetime, timedelta
from botocore.exceptions import ClientError

from utils.s3_manager import S3Manager, StorageClass, UploadProgress
from utils.dynamodb_manager import DynamoDBManager, StreamRecord, VideoMetadata
from utils.eventbridge_manager import EventBridgeManager, EventType
from utils.logger import get_logger, LogLevel
from utils.error_handler import ErrorHandler, ErrorCategory, ErrorSeverity


class TestS3Manager:
    """Unit tests for S3 manager."""
    
    @pytest.fixture
    def s3_config(self):
        """S3 manager configuration."""
        return {
            'bucket_name': 'test-bucket',
            'region': 'us-east-1'
        }
    
    @pytest.fixture
    def s3_manager(self, s3_config):
        """S3 manager instance."""
        with patch('boto3.client') as mock_client:
            with patch('boto3.resource') as mock_resource:
                return S3Manager(**s3_config)
    
    def test_init(self, s3_config):
        """Test S3 manager initialization."""
        with patch('boto3.client') as mock_client:
            with patch('boto3.resource') as mock_resource:
                manager = S3Manager(**s3_config)
                
                assert manager.bucket_name == "test-bucket"
                assert manager.region == "us-east-1"
                mock_client.assert_called_once_with('s3', region_name='us-east-1')
                mock_resource.assert_called_once_with('s3', region_name='us-east-1')
    
    @pytest.mark.asyncio
    async def test_upload_file_success(self, s3_manager):
        """Test successful file upload."""
        mock_file_path = '/tmp/test_file.mp4'
        mock_s3_key = 'videos/test_file.mp4'
        
        with patch('os.path.getsize', return_value=1024):
            with patch.object(s3_manager.s3_client, 'upload_file') as mock_upload:
                with patch.object(s3_manager.s3_client, 'head_object') as mock_head:
                    mock_head.return_value = {
                        'ContentLength': 1024,
                        'ETag': '"test-etag"',
                        'LastModified': datetime.utcnow(),
                        'ContentType': 'video/mp4',
                        'StorageClass': 'INTELLIGENT_TIERING',
                        'Metadata': {}
                    }
                    
                    result = await s3_manager.upload_file(mock_file_path, mock_s3_key)
                    
                    assert result.key == mock_s3_key
                    assert result.size == 1024
                    assert result.content_type == 'video/mp4'
    
    @pytest.mark.asyncio
    async def test_upload_file_with_progress_callback(self, s3_manager):
        """Test file upload with progress callback."""
        mock_file_path = '/tmp/test_file.mp4'
        mock_s3_key = 'videos/test_file.mp4'
        progress_calls = []
        
        def progress_callback(progress):
            progress_calls.append(progress)
        
        with patch('os.path.getsize', return_value=1024):
            with patch.object(s3_manager.s3_client, 'upload_file'):
                with patch.object(s3_manager.s3_client, 'head_object', return_value={
                    'ContentLength': 1024,
                    'ETag': '"test-etag"',
                    'LastModified': datetime.utcnow(),
                    'ContentType': 'video/mp4'
                }):
                    
                    await s3_manager.upload_file(
                        mock_file_path, 
                        mock_s3_key, 
                        progress_callback=progress_callback
                    )
                    
                    # Verify progress callback was called
                    assert len(progress_calls) > 0
    
    @pytest.mark.asyncio
    async def test_get_object_info(self, s3_manager):
        """Test getting object information."""
        mock_s3_key = 'videos/test_file.mp4'
        
        with patch.object(s3_manager.s3_client, 'head_object') as mock_head:
            mock_head.return_value = {
                'ContentLength': 1024,
                'ETag': '"test-etag"',
                'LastModified': datetime.utcnow(),
                'ContentType': 'video/mp4',
                'StorageClass': 'INTELLIGENT_TIERING',
                'Metadata': {'test': 'value'}
            }
            
            result = await s3_manager.get_object_info(mock_s3_key)
            
            assert result.key == mock_s3_key
            assert result.size == 1024
            assert result.content_type == 'video/mp4'
            assert result.metadata == {'test': 'value'}
    
    @pytest.mark.asyncio
    async def test_generate_presigned_url(self, s3_manager):
        """Test generating presigned URL."""
        mock_s3_key = 'videos/test_file.mp4'
        
        with patch.object(s3_manager.s3_client, 'generate_presigned_url') as mock_generate:
            mock_generate.return_value = 'https://test-url.com'
            
            url = s3_manager.generate_presigned_url(mock_s3_key)
            
            assert url == 'https://test-url.com'
            mock_generate.assert_called_once()


class TestDynamoDBManager:
    """Unit tests for DynamoDB manager."""
    
    @pytest.fixture
    def dynamodb_config(self):
        """DynamoDB manager configuration."""
        return {
            'table_name': 'test-table',
            'region': 'us-east-1'
        }
    
    @pytest.fixture
    def dynamodb_manager(self, dynamodb_config):
        """DynamoDB manager instance."""
        with patch('boto3.client') as mock_client:
            with patch('boto3.resource') as mock_resource:
                return DynamoDBManager(**dynamodb_config)
    
    def test_init(self, dynamodb_config):
        """Test DynamoDB manager initialization."""
        with patch('boto3.client') as mock_client:
            with patch('boto3.resource') as mock_resource:
                manager = DynamoDBManager(**dynamodb_config)
                
                assert manager.table_name == "test-table"
                assert manager.region == "us-east-1"
                mock_client.assert_called_once_with('dynamodb', region_name='us-east-1')
                mock_resource.assert_called_once_with('dynamodb', region_name='us-east-1')
    
    @pytest.mark.asyncio
    async def test_put_stream_record(self, dynamodb_manager):
        """Test putting stream record."""
        stream_record = StreamRecord(
            platform='youtube',
            channel_id='test_channel',
            stream_id='test_stream',
            title='Test Stream',
            description='Test Description',
            status='live',
            start_time=datetime.utcnow()
        )
        
        with patch.object(dynamodb_manager.table, 'put_item') as mock_put:
            await dynamodb_manager.put_stream_record(stream_record)
            
            mock_put.assert_called_once()
            call_args = mock_put.call_args[1]
            assert call_args['Item']['platform'] == 'youtube'
            assert call_args['Item']['channel_id'] == 'test_channel'
            assert call_args['Item']['stream_id'] == 'test_stream'
    
    @pytest.mark.asyncio
    async def test_get_stream_record(self, dynamodb_manager):
        """Test getting stream record."""
        mock_platform = 'youtube'
        mock_channel_id = 'test_channel'
        mock_stream_id = 'test_stream'
        
        with patch.object(dynamodb_manager.table, 'get_item') as mock_get:
            mock_get.return_value = {
                'Item': {
                    'PK': f"STREAM#{mock_platform}#{mock_channel_id}",
                    'SK': f"STREAM#{mock_stream_id}",
                    'platform': mock_platform,
                    'channel_id': mock_channel_id,
                    'stream_id': mock_stream_id,
                    'title': 'Test Stream',
                    'status': 'live'
                }
            }
            
            result = await dynamodb_manager.get_stream_record(
                mock_platform, mock_channel_id, mock_stream_id
            )
            
            assert result.platform == mock_platform
            assert result.channel_id == mock_channel_id
            assert result.stream_id == mock_stream_id
            assert result.title == 'Test Stream'
            assert result.status == 'live'
    
    @pytest.mark.asyncio
    async def test_query_streams_by_platform(self, dynamodb_manager):
        """Test querying streams by platform."""
        mock_platform = 'youtube'
        
        with patch.object(dynamodb_manager.table, 'query') as mock_query:
            mock_query.return_value = {
                'Items': [
                    {
                        'PK': f"STREAM#{mock_platform}#channel1",
                        'SK': "STREAM#stream1",
                        'platform': mock_platform,
                        'channel_id': 'channel1',
                        'stream_id': 'stream1',
                        'status': 'live'
                    }
                ]
            }
            
            results = await dynamodb_manager.query_streams_by_platform(mock_platform)
            
            assert len(results) == 1
            assert results[0].platform == mock_platform
            assert results[0].channel_id == 'channel1'
            assert results[0].status == 'live'


class TestEventBridgeManager:
    """Unit tests for EventBridge manager."""
    
    @pytest.fixture
    def eventbridge_config(self):
        """EventBridge manager configuration."""
        return {
            'event_bus_name': 'test-bus',
            'region': 'us-east-1'
        }
    
    @pytest.fixture
    def eventbridge_manager(self, eventbridge_config):
        """EventBridge manager instance."""
        with patch('boto3.client') as mock_client:
            return EventBridgeManager(**eventbridge_config)
    
    def test_init(self, eventbridge_config):
        """Test EventBridge manager initialization."""
        with patch('boto3.client') as mock_client:
            manager = EventBridgeManager(**eventbridge_config)
            
            assert manager.event_bus_name == "test-bus"
            assert manager.region == "us-east-1"
            mock_client.assert_called_once_with('events', region_name='us-east-1')
    
    @pytest.mark.asyncio
    async def test_publish_event(self, eventbridge_manager):
        """Test publishing event."""
        mock_event_type = EventType.STREAM_DETECTED
        mock_detail = MagicMock()
        mock_detail.to_dict.return_value = {'test': 'data'}
        
        with patch.object(eventbridge_manager.events_client, 'put_events') as mock_put:
            mock_put.return_value = {
                'Entries': [{'EventId': 'test-event-id'}]
            }
            
            event_id = await eventbridge_manager.publish_event(mock_event_type, mock_detail)
            
            assert event_id == 'test-event-id'
            mock_put.assert_called_once()
            call_args = mock_put.call_args[1]
            assert call_args['Entries'][0]['Source'] == eventbridge_manager.source
            assert call_args['Entries'][0]['DetailType'] == mock_event_type.value
    
    @pytest.mark.asyncio
    async def test_publish_stream_detected(self, eventbridge_manager):
        """Test publishing stream detected event."""
        mock_platform = 'youtube'
        mock_channel_id = 'test_channel'
        mock_channel_name = 'Test Channel'
        mock_stream_id = 'test_stream'
        mock_stream_title = 'Test Stream'
        
        with patch.object(eventbridge_manager.events_client, 'put_events') as mock_put:
            mock_put.return_value = {
                'Entries': [{'EventId': 'test-event-id'}]
            }
            
            event_id = await eventbridge_manager.publish_stream_detected(
                mock_platform, mock_channel_id, mock_channel_name,
                mock_stream_id, mock_stream_title
            )
            
            assert event_id == 'test-event-id'
            mock_put.assert_called_once()
            call_args = mock_put.call_args[1]
            detail = json.loads(call_args['Entries'][0]['Detail'])
            assert detail['platform'] == mock_platform
            assert detail['channel_id'] == mock_channel_id
            assert detail['channel_name'] == mock_channel_name
            assert detail['stream_id'] == mock_stream_id
            assert detail['stream_title'] == mock_stream_title


class TestLogger:
    """Unit tests for logger utility."""
    
    def test_get_logger(self):
        """Test getting logger instance."""
        logger = get_logger("test_logger")
        
        assert logger.name == "test_logger"
        assert logger.level == LogLevel.INFO
    
    def test_log_levels(self):
        """Test different log levels."""
        logger = get_logger("test_logger", LogLevel.DEBUG)
        
        # Test that log level is set correctly
        assert logger.level == LogLevel.DEBUG
    
    def test_structured_logging(self, capsys):
        """Test structured logging output."""
        logger = get_logger("test_logger")
        
        logger.info("Test message", key1="value1", key2="value2")
        
        captured = capsys.readouterr()
        log_output = json.loads(captured.strip())
        
        assert log_output['message'] == "Test message"
        assert log_output['key1'] == "value1"
        assert log_output['key2'] == "value2"
        assert log_output['level'] == "INFO"
    
    def test_log_metric(self, capsys):
        """Test metric logging."""
        logger = get_logger("test_logger")
        
        logger.log_metric("TestMetric", 100, "Count", dimension1="value1")
        
        captured = capsys.readouterr()
        log_output = json.loads(captured.strip())
        
        assert log_output['metric_name'] == "TestMetric"
        assert log_output['value'] == 100
        assert log_output['unit'] == "Count"
        assert log_output['dimension1'] == "value1"


class TestErrorHandler:
    """Unit tests for error handler."""
    
    def test_init(self):
        """Test error handler initialization."""
        handler = ErrorHandler("test_service")
        
        assert handler.service_name == "test_service"
        assert len(handler.error_history) == 0
    
    def test_classify_error(self):
        """Test error classification."""
        handler = ErrorHandler("test_service")
        
        # Test network error
        network_error = ConnectionError("Connection failed")
        category = handler.classify_error(network_error)
        assert category == ErrorCategory.NETWORK
        
        # Test API error
        api_error = ClientError(
            error_response={'Error': {'Code': 'ThrottlingException'}},
            operation_name='TestOperation'
        )
        category = handler.classify_error(api_error)
        assert category == ErrorCategory.API
        
        # Test validation error
        validation_error = ValueError("Invalid input")
        category = handler.classify_error(validation_error)
        assert category == ErrorCategory.VALIDATION
    
    def test_get_severity(self):
        """Test severity determination."""
        handler = ErrorHandler("test_service")
        
        # Test authentication error
        auth_error = ClientError(
            error_response={'Error': {'Code': 'UnauthenticatedException'}},
            operation_name='TestOperation'
        )
        severity = handler.get_severity(
            ErrorCategory.AUTHENTICATION, auth_error
        )
        assert severity == ErrorSeverity.CRITICAL
        
        # Test network error
        network_error = ConnectionError("Connection failed")
        severity = handler.get_severity(
            ErrorCategory.NETWORK, network_error
        )
        assert severity == ErrorSeverity.HIGH
    
    def test_handle_error(self):
        """Test error handling."""
        handler = ErrorHandler("test_service")
        
        test_error = ValueError("Test error")
        error_info = handler.handle_error(
            test_error, 
            context={"operation": "test_operation"}
        )
        
        assert error_info.error_type == "ValueError"
        assert error_info.error_message == "Test error"
        assert error_info.operation == "test_operation"
        assert len(handler.error_history) == 1
    
    def test_get_error_stats(self):
        """Test getting error statistics."""
        handler = ErrorHandler("test_service")
        
        # Add some errors
        handler.handle_error(ValueError("Error 1"))
        handler.handle_error(ConnectionError("Error 2"))
        handler.handle_error(ValueError("Error 3"))
        
        stats = handler.get_error_stats(hours=24)
        
        assert stats['total_errors'] == 3
        assert 'by_category' in stats
        assert 'by_severity' in stats
        assert 'by_type' in stats