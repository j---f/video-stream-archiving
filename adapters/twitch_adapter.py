"""
Twitch Adapter for Video Stream Archiving System

This module provides integration with Twitch API for detecting
and archiving live streams.
"""

import asyncio
import aiohttp
import json
import base64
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


class TwitchAdapter(BaseAdapter):
    """
    Twitch adapter implementing BaseAdapter interface.
    
    Uses Twitch Helix API for detecting live streams and retrieving
    stream information.
    """
    
    def __init__(self, config: Dict[str, Any]):
        """
        Initialize Twitch adapter.
        
        Args:
            config: Configuration dictionary with API keys and settings
        """
        super().__init__(config)
        
        self.client_id = config.get('client_id')
        self.client_secret = config.get('client_secret')
        self.access_token = None
        self.token_expires_at = None
        
        self.base_url = "https://api.twitch.tv/helix"
        self.max_results_per_page = config.get('max_results_per_page', 100)
        
        # Rate limiting settings
        self.rate_limit_per_minute = config.get('rate_limit_per_minute', 800)
        self.request_count = 0
        self.last_minute_reset = datetime.utcnow()
        
        self.logger = get_logger("TwitchAdapter")
        self.error_handler = get_error_handler("TwitchAdapter")
        
        # HTTP session
        self.session = None
    
    def _get_platform_name(self) -> str:
        """Return platform name."""
        return "twitch"
    
    def _validate_config(self) -> None:
        """Validate adapter configuration."""
        if not self.client_id or not self.client_secret:
            raise ConfigurationError("Twitch client ID and client secret are required")
    
    async def _get_session(self) -> aiohttp.ClientSession:
        """Get or create HTTP session."""
        if self.session is None or self.session.closed:
            timeout = aiohttp.ClientTimeout(total=self.config.get('timeout_seconds', 30))
            headers = {
                'Client-ID': self.client_id,
                'User-Agent': 'VideoStreamArchiving/1.0'
            }
            self.session = aiohttp.ClientSession(timeout=timeout, headers=headers)
        return self.session
    
    async def _get_access_token(self) -> str:
        """
        Get OAuth access token for API requests.
        
        Returns:
            Access token
        """
        # Check if current token is still valid
        if self.access_token and self.token_expires_at and datetime.utcnow() < self.token_expires_at:
            return self.access_token
        
        # Get new token
        auth_string = f"{self.client_id}:{self.client_secret}"
        auth_bytes = auth_string.encode('ascii')
        auth_b64 = base64.b64encode(auth_bytes).decode('ascii')
        
        token_url = "https://id.twitch.tv/oauth2/token"
        headers = {
            'Authorization': f'Basic {auth_b64}',
            'Content-Type': 'application/x-www-form-urlencoded'
        }
        data = {
            'grant_type': 'client_credentials',
            'scope': 'user:read:email channel:read:streams'
        }
        
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(token_url, headers=headers, data=data) as response:
                    if response.status != 200:
                        error_data = await response.json()
                        raise AuthenticationError(f"Failed to get Twitch access token: {error_data}")
                    
                    token_data = await response.json()
                    self.access_token = token_data['access_token']
                    expires_in = token_data.get('expires_in', 3600)
                    self.token_expires_at = datetime.utcnow() + timedelta(seconds=expires_in - 60)  # 1 minute buffer
                    
                    return self.access_token
        
        except aiohttp.ClientError as e:
            raise AuthenticationError(f"Network error getting Twitch access token: {str(e)}")
    
    async def _check_rate_limit(self) -> None:
        """Check and enforce rate limits."""
        now = datetime.utcnow()
        
        # Reset minute counter
        if now - self.last_minute_reset > timedelta(minutes=1):
            self.request_count = 0
            self.last_minute_reset = now
        
        # Check rate limit
        if self.request_count >= self.rate_limit_per_minute:
            sleep_time = 60 - (now - self.last_minute_reset).seconds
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
        
        # Get access token
        access_token = await self._get_access_token()
        
        url = f"{self.base_url}/{endpoint}"
        
        headers = {
            'Authorization': f'Bearer {access_token}',
            'Client-ID': self.client_id
        }
        
        try:
            session = await self._get_session()
            async with session.get(url, headers=headers, params=params) as response:
                self.request_count += 1
                
                # Handle HTTP errors
                if response.status == 401:
                    raise AuthenticationError("Twitch API authentication failed")
                
                elif response.status == 403:
                    error_data = await response.json()
                    raise RateLimitError("Twitch API rate limit exceeded")
                
                elif response.status == 404:
                    raise ChannelNotFoundError("Twitch resource not found")
                
                elif response.status >= 400:
                    error_data = await response.json()
                    raise APIError(f"Twitch API error: {response.status}", response.status, error_data)
                
                return await response.json()
        
        except aiohttp.ClientError as e:
            raise APIError(f"Network error calling Twitch API: {str(e)}")
    
    async def get_channel_info(self, channel_id: str) -> ChannelInfo:
        """
        Retrieve information about a Twitch channel.
        
        Args:
            channel_id: Twitch channel ID or username
            
        Returns:
            ChannelInfo object with channel details
        """
        try:
            # Get user information
            params = {
                'login': channel_id if not channel_id.isdigit() else None,
                'id': channel_id if channel_id.isdigit() else None
            }
            # Remove None values
            params = {k: v for k, v in params.items() if v is not None}
            
            response = await self._make_api_request('users', params)
            
            if not response.get('data'):
                raise ChannelNotFoundError(f"Twitch channel not found: {channel_id}")
            
            user_data = response['data'][0]
            
            # Get channel information
            channel_params = {'broadcaster_id': user_data['id']}
            channel_response = await self._make_api_request('channels', channel_params)
            
            channel_data = channel_response.get('data', [{}])[0]
            
            return ChannelInfo(
                platform=self.platform_name,
                channel_id=user_data['id'],
                channel_name=user_data['login'],
                display_name=user_data['display_name'],
                description=channel_data.get('game_name', ''),
                avatar_url=user_data.get('profile_image_url', ''),
                follower_count=None,  # Requires separate API call
                is_verified=user_data.get('type') == 'partner',
                language=channel_data.get('broadcaster_language'),
                category=channel_data.get('game_name'),
                metadata={
                    'email': user_data.get('email'),
                    'created_at': user_data.get('created_at'),
                    'view_count': user_data.get('view_count'),
                    'channel_title': channel_data.get('title'),
                    'delay': channel_data.get('delay'),
                    'tags': channel_data.get('tags', [])
                }
            )
            
        except Exception as e:
            if isinstance(e, (ChannelNotFoundError, APIError)):
                raise
            self.error_handler.handle_error(e, context={"operation": "get_channel_info", "channel_id": channel_id})
            raise APIError(f"Failed to get Twitch channel info: {str(e)}")
    
    async def check_stream_status(self, channel_id: str) -> StreamInfo:
        """
        Check if a Twitch channel is currently live streaming.
        
        Args:
            channel_id: Twitch channel ID or username
            
        Returns:
            StreamInfo object with current stream status
        """
        try:
            # First get user ID if username provided
            if not channel_id.isdigit():
                user_params = {'login': channel_id}
                user_response = await self._make_api_request('users', user_params)
                
                if not user_response.get('data'):
                    raise ChannelNotFoundError(f"Twitch channel not found: {channel_id}")
                
                actual_channel_id = user_response['data'][0]['id']
            else:
                actual_channel_id = channel_id
            
            # Check stream status
            stream_params = {'user_id': actual_channel_id}
            response = await self._make_api_request('streams', stream_params)
            
            if not response.get('data'):
                # Channel is offline
                return StreamInfo(
                    platform=self.platform_name,
                    channel_id=actual_channel_id,
                    channel_name="",
                    stream_id="",
                    stream_title="",
                    stream_description="",
                    stream_url="",
                    thumbnail_url="",
                    status=StreamStatus.OFFLINE
                )
            
            # Get stream information
            stream_data = response['data'][0]
            
            # Get channel information for additional details
            channel_params = {'broadcaster_id': actual_channel_id}
            channel_response = await self._make_api_request('channels', channel_params)
            channel_data = channel_response.get('data', [{}])[0]
            
            return StreamInfo(
                platform=self.platform_name,
                channel_id=actual_channel_id,
                channel_name=stream_data['user_name'],
                stream_id=stream_data['id'],
                stream_title=stream_data['title'],
                stream_description=stream_data.get('game_name', ''),
                stream_url=f"https://www.twitch.tv/{stream_data['user_login']}",
                thumbnail_url=stream_data.get('thumbnail_url', '').replace('{width}', '1280').replace('{height}', '720'),
                status=StreamStatus.LIVE,
                start_time=datetime.fromisoformat(stream_data['started_at'].replace('Z', '+00:00')),
                viewer_count=stream_data.get('viewer_count', 0),
                language=stream_data.get('language'),
                tags=stream_data.get('tags', []),
                category=stream_data.get('game_name'),
                metadata={
                    'type': stream_data.get('type'),
                    'user_id': stream_data.get('user_id'),
                    'user_login': stream_data.get('user_login'),
                    'game_id': stream_data.get('game_id'),
                    'is_mature': stream_data.get('is_mature', False),
                    'channel_title': channel_data.get('title'),
                    'delay': channel_data.get('delay'),
                    'channel_tags': channel_data.get('tags', [])
                }
            )
            
        except Exception as e:
            if isinstance(e, (ChannelNotFoundError, APIError)):
                raise
            self.error_handler.handle_error(e, context={"operation": "check_stream_status", "channel_id": channel_id})
            raise APIError(f"Failed to check Twitch stream status: {str(e)}")
    
    async def get_stream_url(self, stream_id: str, quality: str = "best") -> str:
        """
        Get direct URL for streaming a Twitch live video.
        
        Args:
            stream_id: Twitch stream ID (user ID)
            quality: Desired video quality
            
        Returns:
            Direct stream URL
        """
        try:
            # Twitch doesn't provide direct stream URLs through API
            # We return the channel URL which can be used with streamlink or similar tools
            # Get user login from stream ID
            user_params = {'id': stream_id}
            user_response = await self._make_api_request('users', user_params)
            
            if not user_response.get('data'):
                raise StreamNotFoundError(f"Twitch user not found: {stream_id}")
            
            user_login = user_response['data'][0]['login']
            return f"https://www.twitch.tv/{user_login}"
            
        except Exception as e:
            self.error_handler.handle_error(e, context={"operation": "get_stream_url", "stream_id": stream_id})
            raise APIError(f"Failed to get Twitch stream URL: {str(e)}")
    
    async def search_channels(self, query: str, limit: int = 10) -> List[ChannelInfo]:
        """
        Search for Twitch channels based on a query string.
        
        Args:
            query: Search query
            limit: Maximum number of results to return
            
        Returns:
            List of ChannelInfo objects matching the search
        """
        try:
            search_params = {
                'query': query,
                'first': min(limit, self.max_results_per_page)
            }
            
            response = await self._make_api_request('search/channels', search_params)
            
            channels = []
            for item in response.get('data', []):
                channels.append(ChannelInfo(
                    platform=self.platform_name,
                    channel_id=item['id'],
                    channel_name=item['broadcaster_login'],
                    display_name=item['display_name'],
                    description=item.get('game_name', ''),
                    avatar_url=item.get('thumbnail_url', ''),
                    follower_count=item.get('follower_count'),
                    is_verified=item.get('is_live', False),  # Twitch uses is_live for search results
                    language=item.get('broadcaster_language'),
                    category=item.get('game_name'),
                    metadata={
                        'is_live': item.get('is_live', False),
                        'title': item.get('title'),
                        'started_at': item.get('started_at'),
                        'tags': item.get('tags', [])
                    }
                ))
            
            return channels
            
        except Exception as e:
            self.error_handler.handle_error(e, context={"operation": "search_channels", "query": query})
            raise APIError(f"Failed to search Twitch channels: {str(e)}")
    
    async def close(self) -> None:
        """Close HTTP session."""
        if self.session and not self.session.closed:
            await self.session.close()
    
    def is_rate_limited(self) -> bool:
        """Check if adapter is currently rate limited."""
        now = datetime.utcnow()
        
        if now - self.last_minute_reset < timedelta(minutes=1):
            return self.request_count >= self.rate_limit_per_minute
        
        return False
    
    async def wait_for_rate_limit_reset(self) -> None:
        """Wait for rate limit to reset if currently limited."""
        if not self.is_rate_limited():
            return
        
        now = datetime.utcnow()
        sleep_time = 60 - (now - self.last_minute_reset).seconds
        
        if sleep_time > 0:
            await asyncio.sleep(sleep_time)
    
    def get_rate_limit_info(self) -> Dict[str, Any]:
        """Get current rate limit information."""
        now = datetime.utcnow()
        
        return {
            "platform": self.platform_name,
            "requests_this_minute": self.request_count,
            "rate_limit_per_minute": self.rate_limit_per_minute,
            "requests_remaining_this_minute": max(0, self.rate_limit_per_minute - self.request_count),
            "last_minute_reset": self.last_minute_reset.isoformat(),
            "token_expires_at": self.token_expires_at.isoformat() if self.token_expires_at else None,
            "has_valid_token": self.access_token is not None and (
                self.token_expires_at is None or 
                datetime.utcnow() < self.token_expires_at
            )
        }