"""
Instagram Adapter for Video Stream Archiving System

This module provides integration with Instagram Basic Display API for detecting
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


class InstagramAdapter(BaseAdapter):
    """
    Instagram adapter implementing BaseAdapter interface.
    
    Uses Instagram Basic Display API for detecting live streams and retrieving
    stream information.
    """
    
    def __init__(self, config: Dict[str, Any]):
        """
        Initialize Instagram adapter.
        
        Args:
            config: Configuration dictionary with API keys and settings
        """
        super().__init__(config)
        
        self.access_token = config.get('access_token')
        self.app_id = config.get('app_id')
        self.app_secret = config.get('app_secret')
        self.base_url = "https://graph.instagram.com"
        self.max_results_per_page = config.get('max_results_per_page', 25)
        
        # Rate limiting settings
        self.rate_limit_per_hour = config.get('rate_limit_per_hour', 200)
        self.request_count = 0
        self.last_hour_reset = datetime.utcnow()
        
        self.logger = get_logger("InstagramAdapter")
        self.error_handler = get_error_handler("InstagramAdapter")
        
        # HTTP session
        self.session = None
    
    def _get_platform_name(self) -> str:
        """Return platform name."""
        return "instagram"
    
    def _validate_config(self) -> None:
        """Validate adapter configuration."""
        if not self.access_token:
            raise ConfigurationError("Instagram access token is required")
    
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
                        raise AuthenticationError("Instagram access token expired or invalid")
                    elif error.get('code') == 4:
                        raise RateLimitError("Instagram API rate limit exceeded")
                    else:
                        raise APIError(f"Instagram API error: {error.get('message', 'Unknown error')}", 
                                     response.status, error_data)
                
                elif response.status == 401:
                    raise AuthenticationError("Instagram API authentication failed")
                
                elif response.status == 403:
                    error_data = await response.json()
                    raise APIError("Instagram API access forbidden", response.status, error_data)
                
                elif response.status == 404:
                    raise ChannelNotFoundError("Instagram user or media not found")
                
                elif response.status >= 400:
                    error_data = await response.json()
                    raise APIError(f"Instagram API error: {response.status}", response.status, error_data)
                
                return await response.json()
        
        except aiohttp.ClientError as e:
            raise APIError(f"Network error calling Instagram API: {str(e)}")
    
    async def get_user_info(self, user_id: str) -> ChannelInfo:
        """
        Retrieve information about an Instagram user.
        
        Args:
            user_id: Instagram user ID or username
            
        Returns:
            ChannelInfo object with user details
        """
        try:
            # Get user information
            params = {
                'fields': 'id,username,account_type,media_count,followers_count,follows_count'
            }
            
            response = await self._make_api_request(user_id, params)
            
            if 'error' in response:
                raise ChannelNotFoundError(f"Instagram user not found: {user_id}")
            
            return ChannelInfo(
                platform=self.platform_name,
                channel_id=response['id'],
                channel_name=response.get('username', response['id']),
                display_name=response.get('username', ''),
                description="",  # Instagram Basic Display API doesn't provide bio
                avatar_url="",  # Need additional permissions for profile picture
                follower_count=response.get('followers_count', 0),
                is_verified=response.get('account_type') == 'BUSINESS',
                metadata={
                    'account_type': response.get('account_type', ''),
                    'media_count': response.get('media_count', 0),
                    'follows_count': response.get('follows_count', 0)
                }
            )
            
        except Exception as e:
            if isinstance(e, (ChannelNotFoundError, APIError)):
                raise
            self.error_handler.handle_error(e, context={"operation": "get_user_info", "user_id": user_id})
            raise APIError(f"Failed to get Instagram user info: {str(e)}")
    
    async def get_channel_info(self, channel_id: str) -> ChannelInfo:
        """
        Retrieve information about an Instagram channel (user).
        
        Args:
            channel_id: Instagram user ID or username
            
        Returns:
            ChannelInfo object with user details
        """
        return await self.get_user_info(channel_id)
    
    async def check_stream_status(self, channel_id: str) -> StreamInfo:
        """
        Check if an Instagram user is currently live streaming.
        
        Args:
            channel_id: Instagram user ID or username
            
        Returns:
            StreamInfo object with current stream status
        """
        try:
            # Instagram Basic Display API has limited live stream support
            # We need to check user's media for live content
            params = {
                'fields': 'id,media_type,media_url,permalink,timestamp,caption',
                'limit': 25
            }
            
            response = await self._make_api_request(f"{channel_id}/media", params)
            
            if not response.get('data'):
                # No media found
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
            
            # Look for live videos in recent media
            live_media = None
            for media in response['data']:
                if media.get('media_type') == 'LIVE_VIDEO':
                    live_media = media
                    break
            
            if not live_media:
                # No live video found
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
            
            # Get user information for channel name
            try:
                user_info = await self.get_user_info(channel_id)
                channel_name = user_info.display_name
            except:
                channel_name = ""
            
            return StreamInfo(
                platform=self.platform_name,
                channel_id=channel_id,
                channel_name=channel_name,
                stream_id=live_media['id'],
                stream_title=live_media.get('caption', '')[:100] if live_media.get('caption') else '',
                stream_description=live_media.get('caption', ''),
                stream_url=live_media.get('permalink', ''),
                thumbnail_url=live_media.get('media_url', ''),
                status=StreamStatus.LIVE,
                start_time=datetime.fromisoformat(live_media['timestamp'].replace('Z', '+00:00')),
                viewer_count=None,  # Instagram doesn't provide viewer count through Basic Display API
                metadata={
                    'media_type': live_media.get('media_type'),
                    'media_url': live_media.get('media_url', '')
                }
            )
            
        except Exception as e:
            if isinstance(e, (ChannelNotFoundError, APIError)):
                raise
            self.error_handler.handle_error(e, context={"operation": "check_stream_status", "channel_id": channel_id})
            raise APIError(f"Failed to check Instagram stream status: {str(e)}")
    
    async def get_stream_url(self, stream_id: str, quality: str = "best") -> str:
        """
        Get direct URL for streaming an Instagram live video.
        
        Args:
            stream_id: Instagram media ID
            quality: Desired video quality
            
        Returns:
            Direct stream URL
        """
        try:
            # Get media details
            params = {
                'fields': 'permalink,media_url'
            }
            
            response = await self._make_api_request(stream_id, params)
            
            if 'error' in response:
                raise StreamNotFoundError(f"Instagram media not found: {stream_id}")
            
            # Return media URL if available, otherwise permalink
            media_url = response.get('media_url')
            if media_url:
                return media_url
            else:
                return response.get('permalink', f"https://www.instagram.com/p/{stream_id}")
            
        except Exception as e:
            self.error_handler.handle_error(e, context={"operation": "get_stream_url", "stream_id": stream_id})
            raise APIError(f"Failed to get Instagram stream URL: {str(e)}")
    
    async def search_channels(self, query: str, limit: int = 10) -> List[ChannelInfo]:
        """
        Search for Instagram users based on a query string.
        
        Args:
            query: Search query
            limit: Maximum number of results to return
            
        Returns:
            List of ChannelInfo objects matching search
        """
        try:
            # Instagram Basic Display API doesn't have a user search endpoint
            # We'll return empty list as search is not supported with current permissions
            self.logger.warning(
                "Instagram user search is not supported with Basic Display API permissions"
            )
            
            return []
            
        except Exception as e:
            self.error_handler.handle_error(e, context={"operation": "search_channels", "query": query})
            raise APIError(f"Failed to search Instagram channels: {str(e)}")
    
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
            "has_valid_token": self.access_token is not None,
            "api_limitations": [
                "Basic Display API has limited live stream support",
                "User search is not supported",
                "Profile pictures and bios require additional permissions"
            ]
        }