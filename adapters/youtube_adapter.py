"""
YouTube Adapter for Video Stream Archiving System

This module provides integration with YouTube Data API for detecting
and archiving live streams.
"""

import asyncio
import aiohttp
import json
from datetime import datetime, timedelta
from typing import Dict, Any, Optional, List
from urllib.parse import urlencode

from .base_adapter import (
    BaseAdapter, StreamInfo, ChannelInfo, StreamStatus,
    APIError, ChannelNotFoundError, StreamNotFoundError,
    RateLimitError, AuthenticationError
)
from utils.logger import get_logger
from utils.error_handler import get_error_handler, retry_with_backoff


class YouTubeAdapter(BaseAdapter):
    """
    YouTube adapter implementing the BaseAdapter interface.
    
    Uses YouTube Data API v3 for detecting live streams and retrieving
    stream information.
    """
    
    def __init__(self, config: Dict[str, Any]):
        """
        Initialize YouTube adapter.
        
        Args:
            config: Configuration dictionary with API keys and settings
        """
        super().__init__(config)
        
        self.api_key = config.get('api_key')
        self.base_url = "https://www.googleapis.com/youtube/v3"
        self.max_results_per_page = config.get('max_results_per_page', 50)
        
        # Rate limiting settings
        self.quota_per_day = config.get('quota_per_day', 10000)
        self.quota_per_minute = config.get('quota_per_minute', 300)
        self.request_count = 0
        self.last_quota_reset = datetime.utcnow()
        self.last_minute_reset = datetime.utcnow()
        
        self.logger = get_logger("YouTubeAdapter")
        self.error_handler = get_error_handler("YouTubeAdapter")
        
        # HTTP session
        self.session = None
    
    def _get_platform_name(self) -> str:
        """Return the platform name."""
        return "youtube"
    
    def _validate_config(self) -> None:
        """Validate adapter configuration."""
        if not self.api_key:
            raise ConfigurationError("YouTube API key is required")
    
    async def _get_session(self) -> aiohttp.ClientSession:
        """Get or create HTTP session."""
        if self.session is None or self.session.closed:
            timeout = aiohttp.ClientTimeout(total=self.config.get('timeout_seconds', 30))
            self.session = aiohttp.ClientSession(timeout=timeout)
        return self.session
    
    async def _check_rate_limit(self) -> None:
        """Check and enforce rate limits."""
        now = datetime.utcnow()
        
        # Reset daily quota
        if now - self.last_quota_reset > timedelta(days=1):
            self.request_count = 0
            self.last_quota_reset = now
        
        # Reset minute quota
        if now - self.last_minute_reset > timedelta(minutes=1):
            self.minute_request_count = 0
            self.last_minute_reset = now
        
        # Check quotas
        if self.request_count >= self.quota_per_day:
            raise RateLimitError("Daily YouTube API quota exceeded")
        
        if hasattr(self, 'minute_request_count') and self.minute_request_count >= self.quota_per_minute:
            sleep_time = 60 - (now - self.last_minute_reset).seconds
            if sleep_time > 0:
                await asyncio.sleep(sleep_time)
    
    async def _make_api_request(self, endpoint: str, params: Dict[str, Any]) -> Dict[str, Any]:
        """
        Make API request with rate limiting and error handling.
        
        Args:
            endpoint: API endpoint
            params: Request parameters
            
        Returns:
            API response data
        """
        await self._check_rate_limit()
        
        # Add API key to parameters
        params['key'] = self.api_key
        
        url = f"{self.base_url}/{endpoint}"
        
        try:
            session = await self._get_session()
            async with session.get(url, params=params) as response:
                self.request_count += 1
                if hasattr(self, 'minute_request_count'):
                    self.minute_request_count += 1
                
                # Handle HTTP errors
                if response.status == 403:
                    error_data = await response.json()
                    if 'quota' in error_data.get('error', {}).get('errors', [{}])[0].get('reason', ''):
                        raise RateLimitError("YouTube API quota exceeded")
                    elif 'forbidden' in error_data.get('error', {}).get('errors', [{}])[0].get('reason', ''):
                        raise AuthenticationError("YouTube API authentication failed")
                    else:
                        raise APIError("YouTube API access forbidden", response.status, error_data)
                
                elif response.status == 404:
                    raise ChannelNotFoundError("YouTube channel or video not found")
                
                elif response.status >= 400:
                    error_data = await response.json()
                    raise APIError(f"YouTube API error: {response.status}", response.status, error_data)
                
                return await response.json()
        
        except aiohttp.ClientError as e:
            raise APIError(f"Network error calling YouTube API: {str(e)}")
    
    async def get_channel_info(self, channel_id: str) -> ChannelInfo:
        """
        Retrieve information about a YouTube channel.
        
        Args:
            channel_id: YouTube channel ID (can be channel ID or custom URL)
            
        Returns:
            ChannelInfo object with channel details
        """
        try:
            # Determine if channel_id is a custom URL or channel ID
            if channel_id.startswith('@'):
                # Custom handle - need to search for it
                search_params = {
                    'part': 'snippet',
                    'q': channel_id,
                    'type': 'channel',
                    'maxResults': 1
                }
                
                search_response = await self._make_api_request('search', search_params)
                
                if not search_response.get('items'):
                    raise ChannelNotFoundError(f"YouTube channel not found: {channel_id}")
                
                channel_data = search_response['items'][0]
                actual_channel_id = channel_data['snippet']['channelId']
            else:
                actual_channel_id = channel_id
            
            # Get channel details
            channel_params = {
                'part': 'snippet,statistics',
                'id': actual_channel_id
            }
            
            response = await self._make_api_request('channels', channel_params)
            
            if not response.get('items'):
                raise ChannelNotFoundError(f"YouTube channel not found: {channel_id}")
            
            channel_data = response['items'][0]
            snippet = channel_data['snippet']
            statistics = channel_data.get('statistics', {})
            
            return ChannelInfo(
                platform=self.platform_name,
                channel_id=actual_channel_id,
                channel_name=snippet.get('title', ''),
                display_name=snippet.get('title', ''),
                description=snippet.get('description', ''),
                avatar_url=snippet.get('thumbnails', {}).get('high', {}).get('url', ''),
                follower_count=int(statistics.get('subscriberCount', 0)),
                is_verified=snippet.get('thumbnails', {}).get('medium', {}).get('url', '') != '',
                language=snippet.get('defaultLanguage'),
                metadata={
                    'country': snippet.get('country'),
                    'published_at': snippet.get('publishedAt'),
                    'view_count': int(statistics.get('viewCount', 0)),
                    'video_count': int(statistics.get('videoCount', 0))
                }
            )
            
        except Exception as e:
            if isinstance(e, (ChannelNotFoundError, APIError)):
                raise
            self.error_handler.handle_error(e, context={"operation": "get_channel_info", "channel_id": channel_id})
            raise APIError(f"Failed to get YouTube channel info: {str(e)}")
    
    async def check_stream_status(self, channel_id: str) -> StreamInfo:
        """
        Check if a YouTube channel is currently live streaming.
        
        Args:
            channel_id: YouTube channel ID
            
        Returns:
            StreamInfo object with current stream status
        """
        try:
            # Search for live streams from the channel
            search_params = {
                'part': 'snippet',
                'channelId': channel_id,
                'type': 'video',
                'eventType': 'live',
                'maxResults': 5
            }
            
            response = await self._make_api_request('search', search_params)
            
            if not response.get('items'):
                # No live streams found
                return StreamInfo(
                    platform=self.platform_name,
                    channel_id=channel_id,
                    channel_name="",
                    stream_id="",
                    stream_title="",
                    stream_description="",
                    stream_url="",
                    thumbnail_url="",
                    status=StreamStatus.OFFLINE
                )
            
            # Get details for the first live stream
            live_video = response['items'][0]
            video_id = live_video['id']['videoId']
            
            # Get detailed video information
            video_params = {
                'part': 'snippet,liveStreamingDetails',
                'id': video_id
            }
            
            video_response = await self._make_api_request('videos', video_params)
            
            if not video_response.get('items'):
                raise StreamNotFoundError(f"YouTube video not found: {video_id}")
            
            video_data = video_response['items'][0]
            snippet = video_data['snippet']
            live_details = video_data.get('liveStreamingDetails', {})
            
            # Determine stream status
            actual_start_time = live_details.get('actualStartTime')
            actual_end_time = live_details.get('actualEndTime')
            
            if actual_end_time:
                status = StreamStatus.ENDED
            elif actual_start_time:
                status = StreamStatus.LIVE
            else:
                status = StreamStatus.SCHEDULED
            
            # Get viewer count for live streams
            viewer_count = None
            if status == StreamStatus.LIVE:
                viewer_count = int(live_details.get('concurrentViewers', 0))
            
            return StreamInfo(
                platform=self.platform_name,
                channel_id=channel_id,
                channel_name=snippet.get('channelTitle', ''),
                stream_id=video_id,
                stream_title=snippet.get('title', ''),
                stream_description=snippet.get('description', ''),
                stream_url=f"https://www.youtube.com/watch?v={video_id}",
                thumbnail_url=snippet.get('thumbnails', {}).get('high', {}).get('url', ''),
                status=status,
                start_time=datetime.fromisoformat(actual_start_time.replace('Z', '+00:00')) if actual_start_time else None,
                end_time=datetime.fromisoformat(actual_end_time.replace('Z', '+00:00')) if actual_end_time else None,
                viewer_count=viewer_count,
                language=snippet.get('defaultLanguage'),
                tags=snippet.get('tags', []),
                category=snippet.get('categoryId'),
                metadata={
                    'published_at': snippet.get('publishedAt'),
                    'scheduled_start_time': live_details.get('scheduledStartTime'),
                    'scheduled_end_time': live_details.get('scheduledEndTime')
                }
            )
            
        except Exception as e:
            if isinstance(e, (StreamNotFoundError, APIError)):
                raise
            self.error_handler.handle_error(e, context={"operation": "check_stream_status", "channel_id": channel_id})
            raise APIError(f"Failed to check YouTube stream status: {str(e)}")
    
    async def get_stream_url(self, stream_id: str, quality: str = "best") -> str:
        """
        Get the direct URL for streaming a YouTube live video.
        
        Args:
            stream_id: YouTube video ID
            quality: Desired video quality
            
        Returns:
            Direct stream URL
        """
        try:
            # YouTube doesn't provide direct stream URLs through the API
            # We return the watch URL which can be used with yt-dlp or similar tools
            return f"https://www.youtube.com/watch?v={stream_id}"
            
        except Exception as e:
            self.error_handler.handle_error(e, context={"operation": "get_stream_url", "stream_id": stream_id})
            raise APIError(f"Failed to get YouTube stream URL: {str(e)}")
    
    async def search_channels(self, query: str, limit: int = 10) -> List[ChannelInfo]:
        """
        Search for YouTube channels based on a query string.
        
        Args:
            query: Search query
            limit: Maximum number of results to return
            
        Returns:
            List of ChannelInfo objects matching the search
        """
        try:
            search_params = {
                'part': 'snippet',
                'q': query,
                'type': 'channel',
                'maxResults': min(limit, self.max_results_per_page)
            }
            
            response = await self._make_api_request('search', search_params)
            
            channels = []
            for item in response.get('items', []):
                snippet = item['snippet']
                channel_id = snippet['channelId']
                
                # Get detailed channel information
                try:
                    channel_info = await self.get_channel_info(channel_id)
                    channels.append(channel_info)
                except Exception as e:
                    self.logger.warning(f"Failed to get details for channel {channel_id}: {str(e)}")
                    continue
            
            return channels
            
        except Exception as e:
            self.error_handler.handle_error(e, context={"operation": "search_channels", "query": query})
            raise APIError(f"Failed to search YouTube channels: {str(e)}")
    
    async def close(self) -> None:
        """Close HTTP session."""
        if self.session and not self.session.closed:
            await self.session.close()
    
    def is_rate_limited(self) -> bool:
        """Check if the adapter is currently rate limited."""
        now = datetime.utcnow()
        
        # Check daily quota
        if self.request_count >= self.quota_per_day:
            return True
        
        # Check minute quota
        if hasattr(self, 'minute_request_count'):
            if now - self.last_minute_reset < timedelta(minutes=1):
                if self.minute_request_count >= self.quota_per_minute:
                    return True
        
        return False
    
    async def wait_for_rate_limit_reset(self) -> None:
        """Wait for rate limit to reset if currently limited."""
        if not self.is_rate_limited():
            return
        
        now = datetime.utcnow()
        
        # Wait for minute reset if needed
        if hasattr(self, 'minute_request_count'):
            if now - self.last_minute_reset < timedelta(minutes=1):
                if self.minute_request_count >= self.quota_per_minute:
                    sleep_time = 60 - (now - self.last_minute_reset).seconds
                    await asyncio.sleep(sleep_time)
                    return
        
        # Wait for daily reset if needed
        if self.request_count >= self.quota_per_day:
            tomorrow = self.last_quota_reset + timedelta(days=1)
            sleep_time = (tomorrow - now).total_seconds()
            await asyncio.sleep(sleep_time)
    
    def get_rate_limit_info(self) -> Dict[str, Any]:
        """Get current rate limit information."""
        now = datetime.utcnow()
        
        return {
            "platform": self.platform_name,
            "requests_today": self.request_count,
            "quota_per_day": self.quota_per_day,
            "quota_remaining_today": max(0, self.quota_per_day - self.request_count),
            "requests_this_minute": getattr(self, 'minute_request_count', 0),
            "quota_per_minute": self.quota_per_minute,
            "quota_remaining_this_minute": max(0, self.quota_per_minute - getattr(self, 'minute_request_count', 0)),
            "last_daily_reset": self.last_quota_reset.isoformat(),
            "last_minute_reset": self.last_minute_reset.isoformat()
        }