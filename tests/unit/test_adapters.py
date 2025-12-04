"""
Unit tests for platform adapters.

This module contains unit tests for all platform adapters
to ensure they work correctly with mock data.
"""

import pytest
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import datetime

from adapters.base_adapter import StreamStatus
from adapters.youtube_adapter import YouTubeAdapter
from adapters.twitch_adapter import TwitchAdapter
from adapters.facebook_adapter import FacebookAdapter
from adapters.instagram_adapter import InstagramAdapter


class TestYouTubeAdapter:
    """Unit tests for YouTube adapter."""
    
    @pytest.fixture
    def youtube_config(self):
        """YouTube adapter configuration."""
        return {
            'api_key': 'test_api_key',
            'max_results_per_page': 10,
            'quota_per_day': 1000,
            'quota_per_minute': 100
        }
    
    @pytest.fixture
    def youtube_adapter(self, youtube_config):
        """YouTube adapter instance."""
        return YouTubeAdapter(youtube_config)
    
    def test_init(self, youtube_config):
        """Test adapter initialization."""
        adapter = YouTubeAdapter(youtube_config)
        assert adapter.platform_name == "youtube"
        assert adapter.api_key == "test_api_key"
        assert adapter.max_results_per_page == 10
    
    @pytest.mark.asyncio
    async def test_get_channel_info_success(self, youtube_adapter):
        """Test successful channel info retrieval."""
        mock_response = {
            'items': [{
                'id': 'test_channel_id',
                'snippet': {
                    'title': 'Test Channel',
                    'description': 'Test Description',
                    'thumbnails': {'high': {'url': 'https://example.com/thumb.jpg'}},
                    'defaultLanguage': 'en'
                },
                'statistics': {
                    'subscriberCount': '1000',
                    'viewCount': '10000',
                    'videoCount': '100'
                }
            }]
        }
        
        with patch.object(youtube_adapter, '_make_api_request', new_callable=AsyncMock) as mock_api:
            mock_api.return_value = mock_response
            
            channel_info = await youtube_adapter.get_channel_info('test_channel')
            
            assert channel_info.platform == "youtube"
            assert channel_info.channel_id == "test_channel_id"
            assert channel_info.channel_name == "Test Channel"
            assert channel_info.follower_count == 1000
            assert channel_info.is_verified == True
    
    @pytest.mark.asyncio
    async def test_get_channel_info_not_found(self, youtube_adapter):
        """Test channel info retrieval when channel not found."""
        mock_response = {'items': []}
        
        with patch.object(youtube_adapter, '_make_api_request', new_callable=AsyncMock) as mock_api:
            mock_api.return_value = mock_response
            
            with pytest.raises(Exception):  # Should raise ChannelNotFoundError
                await youtube_adapter.get_channel_info('nonexistent_channel')
    
    @pytest.mark.asyncio
    async def test_check_stream_status_live(self, youtube_adapter):
        """Test checking stream status for live stream."""
        search_response = {
            'items': [{
                'id': {'videoId': 'test_video_id'}
            }]
        }
        
        video_response = {
            'items': [{
                'id': 'test_video_id',
                'snippet': {
                    'title': 'Test Live Stream',
                    'description': 'Test Description',
                    'channelTitle': 'Test Channel',
                    'thumbnails': {'high': {'url': 'https://example.com/thumb.jpg'}},
                    'defaultLanguage': 'en',
                    'tags': ['test', 'live']
                },
                'liveStreamingDetails': {
                    'actualStartTime': '2023-01-01T00:00:00Z',
                    'concurrentViewers': '500'
                }
            }]
        }
        
        with patch.object(youtube_adapter, '_make_api_request', new_callable=AsyncMock) as mock_api:
            mock_api.side_effect = [search_response, video_response]
            
            stream_info = await youtube_adapter.check_stream_status('test_channel')
            
            assert stream_info.platform == "youtube"
            assert stream_info.channel_id == "test_channel"
            assert stream_info.stream_id == "test_video_id"
            assert stream_info.status == StreamStatus.LIVE
            assert stream_info.viewer_count == 500
    
    @pytest.mark.asyncio
    async def test_check_stream_status_offline(self, youtube_adapter):
        """Test checking stream status for offline channel."""
        mock_response = {'items': []}
        
        with patch.object(youtube_adapter, '_make_api_request', new_callable=AsyncMock) as mock_api:
            mock_api.return_value = mock_response
            
            stream_info = await youtube_adapter.check_stream_status('test_channel')
            
            assert stream_info.platform == "youtube"
            assert stream_info.status == StreamStatus.OFFLINE
    
    @pytest.mark.asyncio
    async def test_get_stream_url(self, youtube_adapter):
        """Test getting stream URL."""
        stream_url = await youtube_adapter.get_stream_url('test_video_id')
        
        assert stream_url == "https://www.youtube.com/watch?v=test_video_id"
    
    @pytest.mark.asyncio
    async def test_search_channels(self, youtube_adapter):
        """Test channel search."""
        mock_response = {
            'items': [{
                'snippet': {
                    'channelId': 'test_channel_id',
                    'title': 'Test Channel',
                    'description': 'Test Description'
                }
            }]
        }
        
        with patch.object(youtube_adapter, '_make_api_request', new_callable=AsyncMock) as mock_api:
            mock_api.return_value = mock_response
            
            channels = await youtube_adapter.search_channels('test query', 10)
            
            assert len(channels) == 1
            assert channels[0].platform == "youtube"
            assert channels[0].channel_id == "test_channel_id"
            assert channels[0].channel_name == "Test Channel"


class TestTwitchAdapter:
    """Unit tests for Twitch adapter."""
    
    @pytest.fixture
    def twitch_config(self):
        """Twitch adapter configuration."""
        return {
            'client_id': 'test_client_id',
            'client_secret': 'test_client_secret',
            'rate_limit_per_minute': 100
        }
    
    @pytest.fixture
    def twitch_adapter(self, twitch_config):
        """Twitch adapter instance."""
        return TwitchAdapter(twitch_config)
    
    def test_init(self, twitch_config):
        """Test adapter initialization."""
        adapter = TwitchAdapter(twitch_config)
        assert adapter.platform_name == "twitch"
        assert adapter.client_id == "test_client_id"
        assert adapter.client_secret == "test_client_secret"
    
    @pytest.mark.asyncio
    async def test_get_access_token(self, twitch_adapter):
        """Test getting access token."""
        mock_response = {
            'access_token': 'test_token',
            'expires_in': 3600
        }
        
        with patch('aiohttp.ClientSession.post') as mock_post:
            mock_post.return_value.__aenter__.return_value.status = 200
            mock_post.return_value.__aenter__.return_value.json = AsyncMock(return_value=mock_response)
            
            token = await twitch_adapter._get_access_token()
            
            assert token == 'test_token'
            assert twitch_adapter.token_expires_at is not None
    
    @pytest.mark.asyncio
    async def test_check_stream_status_live(self, twitch_adapter):
        """Test checking stream status for live stream."""
        user_response = {
            'data': [{
                'id': '123456',
                'login': 'test_channel'
            }]
        }
        
        stream_response = {
            'data': [{
                'id': '123456789',
                'user_name': 'test_channel',
                'title': 'Test Live Stream',
                'game_name': 'Test Game',
                'viewer_count': 500,
                'started_at': '2023-01-01T00:00:00Z',
                'language': 'en',
                'thumbnail_url': 'https://example.com/thumb.jpg'
            }]
        }
        
        with patch.object(twitch_adapter, '_make_api_request', new_callable=AsyncMock) as mock_api:
            mock_api.side_effect = [user_response, stream_response]
            
            stream_info = await twitch_adapter.check_stream_status('test_channel')
            
            assert stream_info.platform == "twitch"
            assert stream_info.channel_id == "123456"
            assert stream_info.stream_id == "123456789"
            assert stream_info.status == StreamStatus.LIVE
            assert stream_info.viewer_count == 500


class TestFacebookAdapter:
    """Unit tests for Facebook adapter."""
    
    @pytest.fixture
    def facebook_config(self):
        """Facebook adapter configuration."""
        return {
            'access_token': 'test_access_token',
            'rate_limit_per_hour': 200
        }
    
    @pytest.fixture
    def facebook_adapter(self, facebook_config):
        """Facebook adapter instance."""
        return FacebookAdapter(facebook_config)
    
    def test_init(self, facebook_config):
        """Test adapter initialization."""
        adapter = FacebookAdapter(facebook_config)
        assert adapter.platform_name == "facebook"
        assert adapter.access_token == "test_access_token"
    
    @pytest.mark.asyncio
    async def test_get_page_info(self, facebook_adapter):
        """Test getting page information."""
        mock_response = {
            'id': 'test_page_id',
            'name': 'Test Page',
            'username': 'testpage',
            'about': 'Test Description',
            'fan_count': 1000,
            'picture': {
                'data': {'url': 'https://example.com/avatar.jpg'}
            },
            'cover': {
                'sources': [{'url': 'https://example.com/cover.jpg'}]
            }
        }
        
        with patch.object(facebook_adapter, '_make_api_request', new_callable=AsyncMock) as mock_api:
            mock_api.return_value = mock_response
            
            page_info = await facebook_adapter.get_page_info('test_page_id')
            
            assert page_info.platform == "facebook"
            assert page_info.channel_id == "test_page_id"
            assert page_info.channel_name == "testpage"
            assert page_info.display_name == "Test Page"
            assert page_info.follower_count == 1000


class TestInstagramAdapter:
    """Unit tests for Instagram adapter."""
    
    @pytest.fixture
    def instagram_config(self):
        """Instagram adapter configuration."""
        return {
            'access_token': 'test_access_token',
            'rate_limit_per_hour': 200
        }
    
    @pytest.fixture
    def instagram_adapter(self, instagram_config):
        """Instagram adapter instance."""
        return InstagramAdapter(instagram_config)
    
    def test_init(self, instagram_config):
        """Test adapter initialization."""
        adapter = InstagramAdapter(instagram_config)
        assert adapter.platform_name == "instagram"
        assert adapter.access_token == "test_access_token"
    
    @pytest.mark.asyncio
    async def test_get_user_info(self, instagram_adapter):
        """Test getting user information."""
        mock_response = {
            'id': 'test_user_id',
            'username': 'testuser',
            'account_type': 'BUSINESS',
            'media_count': 100,
            'followers_count': 1000,
            'follows_count': 500
        }
        
        with patch.object(instagram_adapter, '_make_api_request', new_callable=AsyncMock) as mock_api:
            mock_api.return_value = mock_response
            
            user_info = await instagram_adapter.get_user_info('testuser')
            
            assert user_info.platform == "instagram"
            assert user_info.channel_id == "test_user_id"
            assert user_info.channel_name == "testuser"
            assert user_info.follower_count == 1000
            assert user_info.is_verified == True
    
    @pytest.mark.asyncio
    async def test_search_channels_not_supported(self, instagram_adapter):
        """Test that channel search returns empty list (not supported)."""
        channels = await instagram_adapter.search_channels('test query', 10)
        
        assert channels == []


class TestBaseAdapter:
    """Unit tests for base adapter functionality."""
    
    @pytest.mark.asyncio
    async def test_get_multiple_channel_status(self):
        """Test checking multiple channels concurrently."""
        # This would need to be implemented in each adapter
        # For now, test the concept
        from adapters.base_adapter import BaseAdapter
        
        class MockAdapter(BaseAdapter):
            def _get_platform_name(self):
                return "mock"
            
            def _validate_config(self):
                pass
            
            async def check_stream_status(self, channel_id):
                if channel_id == "live_channel":
                    return MagicMock(
                        platform="mock",
                        channel_id=channel_id,
                        status=StreamStatus.LIVE
                    )
                else:
                    return MagicMock(
                        platform="mock",
                        channel_id=channel_id,
                        status=StreamStatus.OFFLINE
                    )
        
        adapter = MockAdapter({})
        results = await adapter.get_multiple_channel_status([
            "live_channel", "offline_channel", "error_channel"
        ])
        
        assert len(results) == 3
        assert results[0].status == StreamStatus.LIVE
        assert results[1].status == StreamStatus.OFFLINE