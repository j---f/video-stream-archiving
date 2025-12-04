"""
Facebook Adapter for Video Stream Archiving System

This module provides integration with Facebook Live API for detecting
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


class FacebookAdapter(BaseAdapter):
    """
    Facebook adapter implementing BaseAdapter interface.
    
    Uses Facebook Graph API for detecting live streams and retrieving
    stream information.
    """
    
    def __init__(self, config: Dict[str, Any]):
        """
        Initialize Facebook adapter.
        
        Args:
            config: Configuration dictionary with API keys and settings
        """
        super().__init__(config)
        
        self.access_token = config.get('access_token')
        self.app_id = config.get('app_id')
        self.app_secret = config.get('app_secret')
        self.base_url = "https://graph.facebook.com/v18.0"
        self.max_results_per_page = config.get('max_results_per_page', 25)
        
        # Rate limiting settings
        self.rate_limit_per_hour = config.get('rate_limit_per_hour', 200)
        self.request_count = 0
        self.last_hour_reset = datetime.utcnow()
        
        self.logger = get_logger("FacebookAdapter")
        self.error_handler = get_error_handler("FacebookAdapter")
        
        # HTTP session
        self.session = None
    
    def _get_platform_name(self) -> str:
        """Return platform name."""
        return "facebook"
    
    def _validate_config(self) -> None:
        """Validate adapter configuration."""
        if not self.access_token:
            raise ConfigurationError("Facebook access token is required")
    
    async def _get_session(self) -> aiohttp.ClientSession:
        """Get or create HTTP session."""
        if self.session is None or self.session.closed:
            timeout = aiohttp.ClientTimeout(total=self.config.get('timeout_seconds', 30))
            self.session = aiohttp.ClientSession(timeout=timeout)
        return self.session
    
    async def _check_rate_limit(self) -> None:
        """Check and enforce rate limits."""
        now = datetime.utcnow()
        
        # Reset hour counter
        if now - self.last_hour_reset > timedelta(hours=1):
            self.request_count = 0
            self.last_hour_reset = now
        
        # Check rate limit
        if self.request_count >= self.rate_limit_per_hour:
            sleep_time = 3600 - (now - self.last_hour_reset).seconds
            if sleep_time > 0:
                await asyncio.sleep(sleep_time)
    
    async def _make_api_request(self, endpoint: str, params: Dict[str, Any] = None) -> Dict[str, Any]:
        """
        Make API request with authentication and error handling.
        
        Args:
            endpoint: API endpoint
            params: Request parameters
            
        Returns:
            API response data
        """
        await self._check_rate_limit()
        
        # Add access token to parameters
        if params is None:
            params = {}
        params['access_token'] = self.access_token
        
        url = f"{self.base_url}/{endpoint}"
        
        try:
            session = await self._get_session()
            async with session.get(url, params=params) as response:
                self.request_count += 1
                
                # Handle HTTP errors
                if response.status == 400:
                    error_data = await response.json()
                    error = error_data.get('error', {})
                    
                    if error.get('code') == 190:
                        raise AuthenticationError("Facebook access token expired or invalid")
                    elif error.get('code') == 4:
                        raise RateLimitError("Facebook API rate limit exceeded")
                    else:
                        raise APIError(f"Facebook API error: {error.get('message', 'Unknown error')}", 
                                     response.status, error_data)
                
                elif response.status == 401:
                    raise AuthenticationError("Facebook API authentication failed")
                
                elif response.status == 403:
                    error_data = await response.json()
                    raise APIError("Facebook API access forbidden", response.status, error_data)
                
                elif response.status == 404:
                    raise ChannelNotFoundError("Facebook page or video not found")
                
                elif response.status >= 400:
                    error_data = await response.json()
                    raise APIError(f"Facebook API error: {response.status}", response.status, error_data)
                
                return await response.json()
        
        except aiohttp.ClientError as e:
            raise APIError(f"Network error calling Facebook API: {str(e)}")
    
    async def get_page_info(self, page_id: str) -> ChannelInfo:
        """
        Retrieve information about a Facebook page.
        
        Args:
            page_id: Facebook page ID or username
            
        Returns:
            ChannelInfo object with page details
        """
        try:
            # Get page information
            params = {
                'fields': 'id,name,username,about,fan_count,talking_about_count,category,picture.type(large),cover'
            }
            
            response = await self._make_api_request(page_id, params)
            
            if 'error' in response:
                raise ChannelNotFoundError(f"Facebook page not found: {page_id}")
            
            picture_data = response.get('picture', {}).get('data', {})
            cover_data = response.get('cover', {}).get('sources', [{}])[0] if response.get('cover') else {}
            
            return ChannelInfo(
                platform=self.platform_name,
                channel_id=response['id'],
                channel_name=response.get('username', response['id']),
                display_name=response.get('name', ''),
                description=response.get('about', ''),
                avatar_url=picture_data.get('url', ''),
                follower_count=response.get('fan_count', 0),
                is_verified=response.get('verification_status') == 'blue_verified',
                category=response.get('category', ''),
                metadata={
                    'talking_about_count': response.get('talking_about_count', 0),
                    'cover_photo_url': cover_data.get('url', ''),
                    'verification_status': response.get('verification_status', '')
                }
            )
            
        except Exception as e:
            if isinstance(e, (ChannelNotFoundError, APIError)):
                raise
            self.error_handler.handle_error(e, context={"operation": "get_page_info", "page_id": page_id})
            raise APIError(f"Failed to get Facebook page info: {str(e)}")
    
    async def get_channel_info(self, channel_id: str) -> ChannelInfo:
        """
        Retrieve information about a Facebook channel (page).
        
        Args:
            channel_id: Facebook page ID or username
            
        Returns:
            ChannelInfo object with page details
        """
        return await self.get_page_info(channel_id)
    
    async def check_stream_status(self, channel_id: str) -> StreamInfo:
        """
        Check if a Facebook page is currently live streaming.
        
        Args:
            channel_id: Facebook page ID or username
            
        Returns:
            StreamInfo object with current stream status
        """
        try:
            # Get live videos from the page
            params = {
                'fields': 'id,title,description,created_time,live_status,stream_url,permalink_url,thumbnail',
                'limit': 5
            }
            
            response = await self._make_api_request(f"{channel_id}/live_videos", params)
            
            if not response.get('data'):
                # No live videos found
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
            
            # Get the most recent live video
            live_video = response['data'][0]
            
            # Determine stream status
            live_status = live_video.get('live_status', 'UNKNOWN')
            if live_status == 'LIVE':
                status = StreamStatus.LIVE
            elif live_status == 'SCHEDULED_LIVE':
                status = StreamStatus.SCHEDULED
            elif live_status == 'VOD':
                status = StreamStatus.ENDED
            else:
                status = StreamStatus.OFFLINE
            
            # Get page information for channel name
            try:
                page_info = await self.get_page_info(channel_id)
                channel_name = page_info.display_name
            except:
                channel_name = ""
            
            return StreamInfo(
                platform=self.platform_name,
                channel_id=channel_id,
                channel_name=channel_name,
                stream_id=live_video['id'],
                stream_title=live_video.get('title', ''),
                stream_description=live_video.get('description', ''),
                stream_url=live_video.get('permalink_url', ''),
                thumbnail_url=live_video.get('thumbnail', {}).get('url', ''),
                status=status,
                start_time=datetime.fromisoformat(live_video['created_time'].replace('Z', '+00:00')),
                viewer_count=None,  # Facebook doesn't provide viewer count through basic API
                metadata={
                    'live_status': live_status,
                    'stream_url': live_video.get('stream_url', '')
                }
            )
            
        except Exception as e:
            if isinstance(e, (ChannelNotFoundError, APIError)):
                raise
            self.error_handler.handle_error(e, context={"operation": "check_stream_status", "channel_id": channel_id})
            raise APIError(f"Failed to check Facebook stream status: {str(e)}")
    
    async def get_stream_url(self, stream_id: str, quality: str = "best") -> str:
        """
        Get direct URL for streaming a Facebook live video.
        
        Args:
            stream_id: Facebook video ID
            quality: Desired video quality
            
        Returns:
            Direct stream URL
        """
        try:
            # Get video details including stream URL
            params = {
                'fields': 'permalink_url,stream_url'
            }
            
            response = await self._make_api_request(stream_id, params)
            
            if 'error' in response:
                raise StreamNotFoundError(f"Facebook video not found: {stream_id}")
            
            # Return the stream URL if available, otherwise the permalink
            stream_url = response.get('stream_url')
            if stream_url:
                return stream_url
            else:
                return response.get('permalink_url', f"https://www.facebook.com/{stream_id}")
            
        except Exception as e:
            self.error_handler.handle_error(e, context={"operation": "get_stream_url", "stream_id": stream_id})
            raise APIError(f"Failed to get Facebook stream URL: {str(e)}")
    
    async def search_channels(self, query: str, limit: int = 10) -> List[ChannelInfo]:
        """
        Search for Facebook pages based on a query string.
        
        Args:
            query: Search query
            limit: Maximum number of results to return
            
        Returns:
            List of ChannelInfo objects matching search
        """
        try:
            # Facebook Graph API doesn't have a direct page search endpoint
            # We'll use the general search endpoint
            params = {
                'q': query,
                'type': 'page',
                'limit': min(limit, self.max_results_per_page),
                'fields': 'id,name,username,about,fan_count,category,picture.type(large)'
            }
            
            response = await self._make_api_request('search', params)
            
            channels = []
            for item in response.get('data', []):
                picture_data = item.get('picture', {}).get('data', {})
                
                channels.append(ChannelInfo(
                    platform=self.platform_name,
                    channel_id=item['id'],
                    channel_name=item.get('username', item['id']),
                    display_name=item.get('name', ''),
                    description=item.get('about', ''),
                    avatar_url=picture_data.get('url', ''),
                    follower_count=item.get('fan_count', 0),
                    is_verified=False,  # Facebook doesn't provide verification in search
                    category=item.get('category', ''),
                    metadata={}
                ))
            
            return channels
            
        except Exception as e:
            self.error_handler.handle_error(e, context={"operation": "search_channels", "query": query})
            raise APIError(f"Failed to search Facebook channels: {str(e)}")
    
    async def close(self) -> None:
        """Close HTTP session."""
        if self.session and not self.session.closed:
            await self.session.close()
    
    def is_rate_limited(self) -> bool:
        """Check if adapter is currently rate limited."""
        now = datetime.utcnow()
        
        if now - self.last_hour_reset < timedelta(hours=1):
            return self.request_count >= self.rate_limit_per_hour
        
        return False
    
    async def wait_for_rate_limit_reset(self) -> None:
        """Wait for rate limit to reset if currently limited."""
        if not self.is_rate_limited():
            return
        
        now = datetime.utcnow()
        sleep_time = 3600 - (now - self.last_hour_reset).seconds
        
        if sleep_time > 0:
            await asyncio.sleep(sleep_time)
    
    def get_rate_limit_info(self) -> Dict[str, Any]:
        """Get current rate limit information."""
        now = datetime.utcnow()
        
        return {
            "platform": self.platform_name,
            "requests_this_hour": self.request_count,
            "rate_limit_per_hour": self.rate_limit_per_hour,
            "requests_remaining_this_hour": max(0, self.rate_limit_per_hour - self.request_count),
            "last_hour_reset": self.last_hour_reset.isoformat(),
            "has_valid_token": self.access_token is not None
        }