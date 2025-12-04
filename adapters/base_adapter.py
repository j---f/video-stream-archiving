"""
Base Adapter for Video Stream Archiving System

This module defines the abstract base class that all platform adapters must implement.
It provides a common interface for interacting with different video streaming platforms.
"""

from abc import ABC, abstractmethod
from typing import Dict, List, Optional, Any
from dataclasses import dataclass
from datetime import datetime
from enum import Enum


class StreamStatus(Enum):
    """Enumeration for possible stream statuses."""
    LIVE = "live"
    OFFLINE = "offline"
    SCHEDULED = "scheduled"
    ENDED = "ended"
    UNKNOWN = "unknown"


@dataclass
class StreamInfo:
    """Data class representing stream information."""
    platform: str
    channel_id: str
    channel_name: str
    stream_id: str
    stream_title: str
    stream_description: str
    stream_url: str
    thumbnail_url: str
    status: StreamStatus
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    viewer_count: Optional[int] = None
    language: Optional[str] = None
    tags: Optional[List[str]] = None
    category: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None


@dataclass
class ChannelInfo:
    """Data class representing channel information."""
    platform: str
    channel_id: str
    channel_name: str
    display_name: str
    description: str
    avatar_url: str
    follower_count: Optional[int] = None
    is_verified: bool = False
    language: Optional[str] = None
    category: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None


class BaseAdapter(ABC):
    """
    Abstract base class for platform-specific adapters.
    
    All platform adapters must inherit from this class and implement
    the abstract methods to provide a consistent interface for the
    stream detection and archiving system.
    """
    
    def __init__(self, config: Dict[str, Any]):
        """
        Initialize the adapter with platform-specific configuration.
        
        Args:
            config: Dictionary containing platform-specific configuration
                   including API keys, rate limits, and other settings.
        """
        self.config = config
        self.platform_name = self._get_platform_name()
        self._validate_config()
    
    @abstractmethod
    def _get_platform_name(self) -> str:
        """
        Return the name of the platform this adapter handles.
        
        Returns:
            Platform name (e.g., 'youtube', 'twitch', 'facebook', 'instagram')
        """
        pass
    
    @abstractmethod
    def _validate_config(self) -> None:
        """
        Validate the adapter configuration.
        
        Raises:
            ValueError: If required configuration is missing or invalid.
        """
        pass
    
    @abstractmethod
    async def get_channel_info(self, channel_id: str) -> ChannelInfo:
        """
        Retrieve information about a specific channel.
        
        Args:
            channel_id: Platform-specific channel identifier
            
        Returns:
            ChannelInfo object with channel details
            
        Raises:
            ChannelNotFoundError: If channel doesn't exist
            APIError: If API request fails
        """
        pass
    
    @abstractmethod
    async def check_stream_status(self, channel_id: str) -> StreamInfo:
        """
        Check if a channel is currently live streaming.
        
        Args:
            channel_id: Platform-specific channel identifier
            
        Returns:
            StreamInfo object with current stream status
            
        Raises:
            ChannelNotFoundError: If channel doesn't exist
            APIError: If API request fails
        """
        pass
    
    @abstractmethod
    async def get_stream_url(self, stream_id: str, quality: str = "best") -> str:
        """
        Get the direct URL for streaming a live video.
        
        Args:
            stream_id: Platform-specific stream identifier
            quality: Desired video quality (best, worst, 720p, 1080p, etc.)
            
        Returns:
            Direct stream URL that can be used for recording
            
        Raises:
            StreamNotFoundError: If stream doesn't exist or isn't live
            APIError: If API request fails
        """
        pass
    
    @abstractmethod
    async def search_channels(self, query: str, limit: int = 10) -> List[ChannelInfo]:
        """
        Search for channels based on a query string.
        
        Args:
            query: Search query
            limit: Maximum number of results to return
            
        Returns:
            List of ChannelInfo objects matching the search
            
        Raises:
            APIError: If API request fails
        """
        pass
    
    async def get_multiple_channel_status(self, channel_ids: List[str]) -> List[StreamInfo]:
        """
        Check stream status for multiple channels concurrently.
        
        Args:
            channel_ids: List of platform-specific channel identifiers
            
        Returns:
            List of StreamInfo objects with current status for each channel
        """
        import asyncio
        
        tasks = [self.check_stream_status(channel_id) for channel_id in channel_ids]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        stream_infos = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                # Log error and create a default StreamInfo with error status
                stream_info = StreamInfo(
                    platform=self.platform_name,
                    channel_id=channel_ids[i],
                    channel_name="Unknown",
                    stream_id="",
                    stream_title="Error retrieving stream",
                    stream_description=str(result),
                    stream_url="",
                    thumbnail_url="",
                    status=StreamStatus.UNKNOWN
                )
                stream_infos.append(stream_info)
            else:
                stream_infos.append(result)
        
        return stream_infos
    
    def is_rate_limited(self) -> bool:
        """
        Check if the adapter is currently rate limited.
        
        Returns:
            True if rate limited, False otherwise
        """
        return False
    
    async def wait_for_rate_limit_reset(self) -> None:
        """
        Wait for rate limit to reset if currently limited.
        """
        pass
    
    def get_rate_limit_info(self) -> Dict[str, Any]:
        """
        Get current rate limit information.
        
        Returns:
            Dictionary with rate limit details
        """
        return {
            "platform": self.platform_name,
            "requests_per_window": 0,
            "requests_remaining": 0,
            "reset_time": None
        }


class AdapterError(Exception):
    """Base exception for adapter-related errors."""
    pass


class ConfigurationError(AdapterError):
    """Raised when adapter configuration is invalid."""
    pass


class APIError(AdapterError):
    """Raised when API request fails."""
    def __init__(self, message: str, status_code: Optional[int] = None, response_data: Optional[Dict] = None):
        super().__init__(message)
        self.status_code = status_code
        self.response_data = response_data


class ChannelNotFoundError(APIError):
    """Raised when a channel cannot be found."""
    pass


class StreamNotFoundError(APIError):
    """Raised when a stream cannot be found or accessed."""
    pass


class RateLimitError(APIError):
    """Raised when API rate limit is exceeded."""
    def __init__(self, message: str, retry_after: Optional[int] = None):
        super().__init__(message)
        self.retry_after = retry_after


class AuthenticationError(APIError):
    """Raised when API authentication fails."""
    pass