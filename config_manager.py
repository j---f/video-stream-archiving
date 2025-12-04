"""
Configuration Manager for Video Stream Archiving System

This module provides centralized configuration management with support for
SSM Parameter Store, environment variables, and runtime validation.
"""

import os
import json
import boto3
from datetime import datetime, timedelta
from typing import Dict, Any, Optional, List, Union
from dataclasses import dataclass, field
from enum import Enum

from utils.logger import get_logger
from utils.error_handler import get_error_handler, retry_with_backoff


class ConfigSource(Enum):
    """Configuration source options."""
    ENVIRONMENT = "environment"
    SSM_PARAMETER_STORE = "ssm_parameter_store"
    SECRETS_MANAGER = "secrets_manager"
    FILE = "file"


class ParameterType(Enum):
    """SSM Parameter types."""
    STRING = "String"
    STRING_LIST = "StringList"
    SECURE_STRING = "SecureString"


@dataclass
class ChannelConfig:
    """Configuration for a monitored channel."""
    platform: str
    channel_id: str
    channel_name: str
    enabled: bool = True
    check_interval_minutes: int = 5
    quality: str = "best"
    record_chat: bool = False
    record_metadata: bool = True
    auto_start: bool = True
    tags: Dict[str, str] = field(default_factory=dict)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            'platform': self.platform,
            'channel_id': self.channel_id,
            'channel_name': self.channel_name,
            'enabled': self.enabled,
            'check_interval_minutes': self.check_interval_minutes,
            'quality': self.quality,
            'record_chat': self.record_chat,
            'record_metadata': self.record_metadata,
            'auto_start': self.auto_start,
            'tags': self.tags
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'ChannelConfig':
        """Create from dictionary."""
        return cls(
            platform=data['platform'],
            channel_id=data['channel_id'],
            channel_name=data['channel_name'],
            enabled=data.get('enabled', True),
            check_interval_minutes=data.get('check_interval_minutes', 5),
            quality=data.get('quality', 'best'),
            record_chat=data.get('record_chat', False),
            record_metadata=data.get('record_metadata', True),
            auto_start=data.get('auto_start', True),
            tags=data.get('tags', {})
        )


@dataclass
class PlatformConfig:
    """Configuration for a platform adapter."""
    platform: str
    api_key: str
    api_secret: Optional[str] = None
    access_token: Optional[str] = None
    refresh_token: Optional[str] = None
    client_id: Optional[str] = None
    client_secret: Optional[str] = None
    rate_limit_per_minute: int = 60
    timeout_seconds: int = 30
    retry_attempts: int = 3
    retry_delay_seconds: float = 1.0
    additional_config: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            'platform': self.platform,
            'api_key': self.api_key,
            'api_secret': self.api_secret,
            'access_token': self.access_token,
            'refresh_token': self.refresh_token,
            'client_id': self.client_id,
            'client_secret': self.client_secret,
            'rate_limit_per_minute': self.rate_limit_per_minute,
            'timeout_seconds': self.timeout_seconds,
            'retry_attempts': self.retry_attempts,
            'retry_delay_seconds': self.retry_delay_seconds,
            'additional_config': self.additional_config
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'PlatformConfig':
        """Create from dictionary."""
        return cls(
            platform=data['platform'],
            api_key=data['api_key'],
            api_secret=data.get('api_secret'),
            access_token=data.get('access_token'),
            refresh_token=data.get('refresh_token'),
            client_id=data.get('client_id'),
            client_secret=data.get('client_secret'),
            rate_limit_per_minute=data.get('rate_limit_per_minute', 60),
            timeout_seconds=data.get('timeout_seconds', 30),
            retry_attempts=data.get('retry_attempts', 3),
            retry_delay_seconds=data.get('retry_delay_seconds', 1.0),
            additional_config=data.get('additional_config', {})
        )


@dataclass
class StorageConfig:
    """Configuration for storage settings."""
    video_bucket: str
    thumbnail_bucket: str
    metadata_bucket: Optional[str] = None
    storage_class: str = "INTELLIGENT_TIERING"
    lifecycle_days: int = 90
    glacier_transition_days: int = 30
    deep_archive_transition_days: int = 90
    encryption_enabled: bool = True
    kms_key_id: Optional[str] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            'video_bucket': self.video_bucket,
            'thumbnail_bucket': self.thumbnail_bucket,
            'metadata_bucket': self.metadata_bucket,
            'storage_class': self.storage_class,
            'lifecycle_days': self.lifecycle_days,
            'glacier_transition_days': self.glacier_transition_days,
            'deep_archive_transition_days': self.deep_archive_transition_days,
            'encryption_enabled': self.encryption_enabled,
            'kms_key_id': self.kms_key_id
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'StorageConfig':
        """Create from dictionary."""
        return cls(
            video_bucket=data['video_bucket'],
            thumbnail_bucket=data['thumbnail_bucket'],
            metadata_bucket=data.get('metadata_bucket'),
            storage_class=data.get('storage_class', 'INTELLIGENT_TIERING'),
            lifecycle_days=data.get('lifecycle_days', 90),
            glacier_transition_days=data.get('glacier_transition_days', 30),
            deep_archive_transition_days=data.get('deep_archive_transition_days', 90),
            encryption_enabled=data.get('encryption_enabled', True),
            kms_key_id=data.get('kms_key_id')
        )


@dataclass
class DatabaseConfig:
    """Configuration for database settings."""
    table_name: str
    region: str
    read_capacity: Optional[int] = None
    write_capacity: Optional[int] = None
    billing_mode: str = "PAY_PER_REQUEST"
    stream_enabled: bool = True
    ttl_enabled: bool = True
    ttl_attribute_name: str = "ttl"
    ttl_days: int = 365
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            'table_name': self.table_name,
            'region': self.region,
            'read_capacity': self.read_capacity,
            'write_capacity': self.write_capacity,
            'billing_mode': self.billing_mode,
            'stream_enabled': self.stream_enabled,
            'ttl_enabled': self.ttl_enabled,
            'ttl_attribute_name': self.ttl_attribute_name,
            'ttl_days': self.ttl_days
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'DatabaseConfig':
        """Create from dictionary."""
        return cls(
            table_name=data['table_name'],
            region=data['region'],
            read_capacity=data.get('read_capacity'),
            write_capacity=data.get('write_capacity'),
            billing_mode=data.get('billing_mode', 'PAY_PER_REQUEST'),
            stream_enabled=data.get('stream_enabled', True),
            ttl_enabled=data.get('ttl_enabled', True),
            ttl_attribute_name=data.get('ttl_attribute_name', 'ttl'),
            ttl_days=data.get('ttl_days', 365)
        )


class ConfigManager:
    """
    Centralized configuration manager with multiple source support.
    """
    
    def __init__(self, 
                 environment: Optional[str] = None,
                 parameter_prefix: str = "/video-archiving"):
        """
        Initialize configuration manager.
        
        Args:
            environment: Environment name (development, staging, production)
            parameter_prefix: SSM Parameter Store prefix
        """
        self.environment = environment or os.environ.get('ENVIRONMENT', 'development')
        self.parameter_prefix = parameter_prefix
        
        self.logger = get_logger("ConfigManager")
        self.error_handler = get_error_handler("ConfigManager")
        
        # Initialize AWS clients
        self.ssm_client = boto3.client('ssm')
        self.secrets_client = boto3.client('secretsmanager')
        
        # Configuration cache
        self._config_cache: Dict[str, Any] = {}
        self._cache_expiry: Dict[str, datetime] = {}
        self._cache_ttl_minutes = 15
        
        # Load initial configuration
        self._load_configuration()
    
    def _load_configuration(self) -> None:
        """Load configuration from all sources."""
        try:
            # Load environment-specific configuration
            self._load_environment_config()
            
            # Load SSM parameters
            self._load_ssm_parameters()
            
            # Load secrets
            self._load_secrets()
            
            self.logger.info(
                f"Configuration loaded successfully",
                environment=self.environment
            )
            
        except Exception as e:
            self.error_handler.handle_error(
                e,
                context={
                    "operation": "load_configuration",
                    "environment": self.environment
                }
            )
            raise
    
    def _load_environment_config(self) -> None:
        """Load configuration from environment variables."""
        env_mappings = {
            'ENVIRONMENT': 'environment',
            'AWS_REGION': 'region',
            'LOG_LEVEL': 'log_level',
            'VIDEO_BUCKET': 'storage.video_bucket',
            'THUMBNAIL_BUCKET': 'storage.thumbnail_bucket',
            'METADATA_BUCKET': 'storage.metadata_bucket',
            'DYNAMODB_TABLE': 'database.table_name',
            'EVENT_BUS_NAME': 'event_bus_name'
        }
        
        for env_var, config_key in env_mappings.items():
            value = os.environ.get(env_var)
            if value:
                self._set_nested_value(config_key, value)
    
    @retry_with_backoff()
    def _load_ssm_parameters(self) -> None:
        """Load configuration from SSM Parameter Store."""
        try:
            # Get all parameters with our prefix
            paginator = self.ssm_client.get_paginator('get_parameters_by_path')
            
            path = f"{self.parameter_prefix}/{self.environment}"
            
            for page in paginator.paginate(
                Path=path,
                Recursive=True,
                WithDecryption=True
            ):
                for parameter in page.get('Parameters', []):
                    # Remove prefix from parameter name
                    param_name = parameter['Name'].replace(f"{self.parameter_prefix}/{self.environment}/", "")
                    param_value = parameter['Value']
                    
                    # Parse JSON values
                    if param_value.startswith('{') or param_value.startswith('['):
                        try:
                            param_value = json.loads(param_value)
                        except json.JSONDecodeError:
                            pass  # Keep as string if not valid JSON
                    
                    self._set_nested_value(param_name, param_value)
            
        except Exception as e:
            self.logger.warning(
                f"Failed to load SSM parameters",
                error=str(e)
            )
    
    @retry_with_backoff()
    def _load_secrets(self) -> None:
        """Load secrets from AWS Secrets Manager."""
        try:
            # Get secrets for our environment
            secret_name = f"video-archiving/{self.environment}"
            
            response = self.secrets_client.get_secret_value(SecretId=secret_name)
            secret_string = response.get('SecretString')
            
            if secret_string:
                try:
                    secrets = json.loads(secret_string)
                    for key, value in secrets.items():
                        self._set_nested_value(f"secrets.{key}", value)
                except json.JSONDecodeError:
                    self.logger.warning(
                        f"Secret value is not valid JSON",
                        secret_name=secret_name
                    )
            
        except Exception as e:
            self.logger.warning(
                f"Failed to load secrets",
                error=str(e)
            )
    
    def _set_nested_value(self, key: str, value: Any) -> None:
        """Set a nested value in the configuration cache."""
        keys = key.split('.')
        current = self._config_cache
        
        for k in keys[:-1]:
            if k not in current:
                current[k] = {}
            current = current[k]
        
        current[keys[-1]] = value
    
    def get(self, key: str, default: Any = None) -> Any:
        """
        Get a configuration value by key.
        
        Args:
            key: Configuration key (supports dot notation)
            default: Default value if key not found
            
        Returns:
            Configuration value
        """
        keys = key.split('.')
        current = self._config_cache
        
        try:
            for k in keys:
                current = current[k]
            return current
        except (KeyError, TypeError):
            return default
    
    def get_channel_configs(self) -> List[ChannelConfig]:
        """
        Get all channel configurations.
        
        Returns:
            List of ChannelConfig objects
        """
        channels_data = self.get('channels', [])
        return [ChannelConfig.from_dict(channel) for channel in channels_data]
    
    def get_platform_config(self, platform: str) -> Optional[PlatformConfig]:
        """
        Get platform configuration.
        
        Args:
            platform: Platform name
            
        Returns:
            PlatformConfig object or None if not found
        """
        platforms = self.get('platforms', {})
        platform_data = platforms.get(platform)
        
        if platform_data:
            return PlatformConfig.from_dict(platform_data)
        
        return None
    
    def get_storage_config(self) -> StorageConfig:
        """
        Get storage configuration.
        
        Returns:
            StorageConfig object
        """
        storage_data = self.get('storage', {})
        
        # Set defaults if not configured
        defaults = {
            'video_bucket': os.environ.get('VIDEO_BUCKET', ''),
            'thumbnail_bucket': os.environ.get('THUMBNAIL_BUCKET', ''),
            'metadata_bucket': os.environ.get('METADATA_BUCKET'),
        }
        
        for key, value in defaults.items():
            if key not in storage_data and value:
                storage_data[key] = value
        
        return StorageConfig.from_dict(storage_data)
    
    def get_database_config(self) -> DatabaseConfig:
        """
        Get database configuration.
        
        Returns:
            DatabaseConfig object
        """
        db_data = self.get('database', {})
        
        # Set defaults if not configured
        defaults = {
            'table_name': os.environ.get('DYNAMODB_TABLE', ''),
            'region': os.environ.get('AWS_REGION', 'us-east-1')
        }
        
        for key, value in defaults.items():
            if key not in db_data and value:
                db_data[key] = value
        
        return DatabaseConfig.from_dict(db_data)
    
    def get_enabled_channels(self, platform: Optional[str] = None) -> List[ChannelConfig]:
        """
        Get enabled channels, optionally filtered by platform.
        
        Args:
            platform: Platform filter (optional)
            
        Returns:
            List of enabled ChannelConfig objects
        """
        channels = self.get_channel_configs()
        
        if platform:
            channels = [c for c in channels if c.platform == platform]
        
        return [c for c in channels if c.enabled]
    
    def validate_configuration(self) -> List[str]:
        """
        Validate the loaded configuration.
        
        Returns:
            List of validation errors
        """
        errors = []
        
        # Validate storage configuration
        storage_config = self.get_storage_config()
        if not storage_config.video_bucket:
            errors.append("Video bucket not configured")
        
        if not storage_config.thumbnail_bucket:
            errors.append("Thumbnail bucket not configured")
        
        # Validate database configuration
        db_config = self.get_database_config()
        if not db_config.table_name:
            errors.append("DynamoDB table name not configured")
        
        # Validate platform configurations
        platforms = self.get('platforms', {})
        for platform_name, platform_data in platforms.items():
            if not platform_data.get('api_key'):
                errors.append(f"API key not configured for platform: {platform_name}")
        
        # Validate channel configurations
        channels = self.get_channel_configs()
        for channel in channels:
            if not channel.platform:
                errors.append(f"Platform not specified for channel: {channel.channel_name}")
            
            if not channel.channel_id:
                errors.append(f"Channel ID not specified for channel: {channel.channel_name}")
        
        return errors
    
    def refresh_configuration(self) -> None:
        """Force refresh of configuration from all sources."""
        self._config_cache.clear()
        self._cache_expiry.clear()
        self._load_configuration()
    
    def update_parameter(self, 
                        key: str, 
                        value: Any, 
                        parameter_type: ParameterType = ParameterType.STRING,
                        description: Optional[str] = None) -> None:
        """
        Update a parameter in SSM Parameter Store.
        
        Args:
            key: Parameter key
            value: Parameter value
            parameter_type: Parameter type
            description: Parameter description
        """
        try:
            parameter_name = f"{self.parameter_prefix}/{self.environment}/{key}"
            
            # Convert complex values to JSON
            if isinstance(value, (dict, list)):
                value = json.dumps(value)
            
            self.ssm_client.put_parameter(
                Name=parameter_name,
                Value=str(value),
                Type=parameter_type.value,
                Description=description,
                Overwrite=True
            )
            
            # Update cache
            self._set_nested_value(key, value)
            
            self.logger.info(
                f"Updated SSM parameter",
                key=key,
                parameter_name=parameter_name
            )
            
        except Exception as e:
            self.error_handler.handle_error(
                e,
                context={
                    "operation": "update_parameter",
                    "key": key
                }
            )
            raise
    
    def get_all_config(self) -> Dict[str, Any]:
        """
        Get all configuration as a dictionary.
        
        Returns:
            Complete configuration dictionary
        """
        return self._config_cache.copy()
    
    def export_configuration(self, include_secrets: bool = False) -> Dict[str, Any]:
        """
        Export configuration for backup or migration.
        
        Args:
            include_secrets: Whether to include secret values
            
        Returns:
            Exported configuration
        """
        config = self.get_all_config()
        
        if not include_secrets:
            # Remove sensitive data
            config.pop('secrets', None)
            
            # Remove API keys and secrets from platform configs
            platforms = config.get('platforms', {})
            for platform_name, platform_data in platforms.items():
                platform_data.pop('api_key', None)
                platform_data.pop('api_secret', None)
                platform_data.pop('access_token', None)
                platform_data.pop('refresh_token', None)
                platform_data.pop('client_secret', None)
        
        return {
            'environment': self.environment,
            'exported_at': datetime.utcnow().isoformat(),
            'configuration': config
        }
    
    def import_configuration(self, config_data: Dict[str, Any], merge: bool = True) -> None:
        """
        Import configuration from exported data.
        
        Args:
            config_data: Exported configuration data
            merge: Whether to merge with existing config or replace
        """
        try:
            if not merge:
                self._config_cache.clear()
            
            configuration = config_data.get('configuration', {})
            
            for key, value in configuration.items():
                self._set_nested_value(key, value)
            
            self.logger.info(
                f"Configuration imported successfully",
                source_environment=config_data.get('environment'),
                merge=merge
            )
            
        except Exception as e:
            self.error_handler.handle_error(
                e,
                context={
                    "operation": "import_configuration",
                    "merge": merge
                }
            )
            raise