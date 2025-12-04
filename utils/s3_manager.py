"""
S3 Manager Utility for Video Stream Archiving System

This module provides S3 operations with multipart upload support,
progress tracking, and optimized handling for large video files.
"""

import os
import boto3
import threading
from datetime import datetime, timedelta
from typing import Dict, Any, Optional, List, Callable, Union, BinaryIO
from dataclasses import dataclass, field
from enum import Enum
import json
import uuid
from botocore.exceptions import ClientError, BotoCoreError
from botocore.config import Config

from .logger import get_logger
from .error_handler import get_error_handler, retry_with_backoff


class StorageClass(Enum):
    """S3 storage class options."""
    STANDARD = "STANDARD"
    REDUCED_REDUNDANCY = "REDUCED_REDUNDANCY"
    STANDARD_IA = "STANDARD_IA"
    ONEZONE_IA = "ONEZONE_IA"
    INTELLIGENT_TIERING = "INTELLIGENT_TIERING"
    GLACIER = "GLACIER"
    DEEP_ARCHIVE = "DEEP_ARCHIVE"
    OUTPOSTS = "OUTPOSTS"
    GLACIER_IR = "GLACIER_IR"


@dataclass
class UploadProgress:
    """Data class representing upload progress."""
    bytes_uploaded: int = 0
    total_bytes: int = 0
    percentage: float = 0.0
    parts_completed: int = 0
    total_parts: int = 0
    start_time: datetime = field(default_factory=datetime.utcnow)
    last_update_time: datetime = field(default_factory=datetime.utcnow)
    
    @property
    def elapsed_time(self) -> timedelta:
        """Get elapsed time since upload started."""
        return datetime.utcnow() - self.start_time
    
    @property
    def upload_rate(self) -> float:
        """Get upload rate in bytes per second."""
        elapsed = self.elapsed_time.total_seconds()
        return self.bytes_uploaded / elapsed if elapsed > 0 else 0.0
    
    @property
    def eta(self) -> Optional[timedelta]:
        """Get estimated time remaining."""
        if self.upload_rate <= 0:
            return None
        
        remaining_bytes = self.total_bytes - self.bytes_uploaded
        remaining_seconds = remaining_bytes / self.upload_rate
        return timedelta(seconds=remaining_seconds)


@dataclass
class S3ObjectInfo:
    """Data class representing S3 object information."""
    key: str
    bucket: str
    size: int
    etag: str
    last_modified: datetime
    storage_class: StorageClass
    content_type: str
    metadata: Dict[str, str] = field(default_factory=dict)
    
    @property
    def url(self) -> str:
        """Get S3 object URL."""
        return f"s3://{self.bucket}/{self.key}"


class MultipartUpload:
    """
    Manages multipart upload operations with progress tracking.
    """
    
    def __init__(self, 
                 bucket: str,
                 key: str,
                 upload_id: str,
                 part_size: int = 8 * 1024 * 1024,  # 8MB default
                 max_concurrency: int = 10):
        """
        Initialize multipart upload.
        
        Args:
            bucket: S3 bucket name
            key: S3 object key
            upload_id: Multipart upload ID
            part_size: Size of each part in bytes
            max_concurrency: Maximum number of concurrent uploads
        """
        self.bucket = bucket
        self.key = key
        self.upload_id = upload_id
        self.part_size = part_size
        self.max_concurrency = max_concurrency
        
        self.progress = UploadProgress()
        self.completed_parts: List[Dict[str, Any]] = []
        self.logger = get_logger("MultipartUpload")
        self.error_handler = get_error_handler("S3Manager")
        
        # Thread safety
        self._lock = threading.Lock()
        
        # Boto3 S3 client with optimized configuration
        config = Config(
            max_pool_connections=max_concurrency * 2,
            retries={'max_attempts': 10, 'mode': 'adaptive'},
            max_multipart_concurrency=max_concurrency
        )
        self.s3_client = boto3.client('s3', config=config)
    
    def upload_part(self, part_number: int, data: bytes) -> Dict[str, Any]:
        """
        Upload a single part.
        
        Args:
            part_number: Part number (1-based)
            data: Part data
            
        Returns:
            Part information dictionary
        """
        try:
            response = self.s3_client.upload_part(
                Bucket=self.bucket,
                Key=self.key,
                PartNumber=part_number,
                UploadId=self.upload_id,
                Body=data
            )
            
            part_info = {
                'PartNumber': part_number,
                'ETag': response['ETag']
            }
            
            # Update progress
            with self._lock:
                self.completed_parts.append(part_info)
                self.progress.bytes_uploaded += len(data)
                self.progress.parts_completed = len(self.completed_parts)
                self.progress.percentage = (self.progress.bytes_uploaded / self.progress.total_bytes) * 100
                self.progress.last_update_time = datetime.utcnow()
            
            self.logger.debug(
                f"Uploaded part {part_number}",
                part_size=len(data),
                total_uploaded=self.progress.bytes_uploaded,
                percentage=f"{self.progress.percentage:.2f}%"
            )
            
            return part_info
            
        except Exception as e:
            self.error_handler.handle_error(
                e,
                context={
                    "operation": "upload_part",
                    "bucket": self.bucket,
                    "key": self.key,
                    "part_number": part_number
                }
            )
            raise
    
    def complete_upload(self) -> Dict[str, Any]:
        """
        Complete the multipart upload.
        
        Returns:
            Complete upload response
        """
        try:
            # Sort parts by part number
            self.completed_parts.sort(key=lambda x: x['PartNumber'])
            
            response = self.s3_client.complete_multipart_upload(
                Bucket=self.bucket,
                Key=self.key,
                UploadId=self.upload_id,
                MultipartUpload={'Parts': self.completed_parts}
            )
            
            self.logger.info(
                f"Multipart upload completed",
                bucket=self.bucket,
                key=self.key,
                total_size=self.progress.bytes_uploaded,
                parts_count=len(self.completed_parts),
                duration=self.progress.elapsed_time.total_seconds()
            )
            
            return response
            
        except Exception as e:
            self.error_handler.handle_error(
                e,
                context={
                    "operation": "complete_upload",
                    "bucket": self.bucket,
                    "key": self.key,
                    "upload_id": self.upload_id
                }
            )
            raise
    
    def abort_upload(self) -> None:
        """Abort the multipart upload."""
        try:
            self.s3_client.abort_multipart_upload(
                Bucket=self.bucket,
                Key=self.key,
                UploadId=self.upload_id
            )
            
            self.logger.warning(
                f"Multipart upload aborted",
                bucket=self.bucket,
                key=self.key,
                upload_id=self.upload_id
            )
            
        except Exception as e:
            self.error_handler.handle_error(
                e,
                context={
                    "operation": "abort_upload",
                    "bucket": self.bucket,
                    "key": self.key,
                    "upload_id": self.upload_id
                }
            )
            raise


class S3Manager:
    """
    High-level S3 manager with optimized operations for video files.
    """
    
    def __init__(self, 
                 bucket_name: str,
                 region: Optional[str] = None,
                 default_storage_class: StorageClass = StorageClass.INTELLIGENT_TIERING):
        """
        Initialize S3 manager.
        
        Args:
            bucket_name: S3 bucket name
            region: AWS region
            default_storage_class: Default storage class for uploads
        """
        self.bucket_name = bucket_name
        self.default_storage_class = default_storage_class
        self.region = region or os.environ.get('AWS_REGION', 'us-east-1')
        
        self.logger = get_logger("S3Manager")
        self.error_handler = get_error_handler("S3Manager")
        
        # Initialize S3 client and resource
        self.s3_client = boto3.client('s3', region_name=self.region)
        self.s3_resource = boto3.resource('s3', region_name=self.region)
        self.bucket = self.s3_resource.Bucket(self.bucket_name)
        
        # Default configuration for uploads
        self.default_part_size = 16 * 1024 * 1024  # 16MB
        self.max_concurrency = 10
    
    @retry_with_backoff()
    def upload_file(self, 
                   file_path: str,
                   s3_key: str,
                   storage_class: Optional[StorageClass] = None,
                   metadata: Optional[Dict[str, str]] = None,
                   content_type: Optional[str] = None,
                   progress_callback: Optional[Callable[[UploadProgress], None]] = None) -> S3ObjectInfo:
        """
        Upload a file to S3 with automatic multipart upload for large files.
        
        Args:
            file_path: Local file path
            s3_key: S3 object key
            storage_class: Storage class to use
            metadata: Object metadata
            content_type: Content type
            progress_callback: Progress callback function
            
        Returns:
            S3ObjectInfo with upload details
        """
        file_size = os.path.getsize(file_path)
        storage_class = storage_class or self.default_storage_class
        
        # Use multipart upload for files larger than 100MB
        if file_size > 100 * 1024 * 1024:
            return self._multipart_upload_file(
                file_path, s3_key, storage_class, metadata, content_type, progress_callback
            )
        else:
            return self._simple_upload_file(
                file_path, s3_key, storage_class, metadata, content_type
            )
    
    def _simple_upload_file(self,
                           file_path: str,
                           s3_key: str,
                           storage_class: StorageClass,
                           metadata: Optional[Dict[str, str]],
                           content_type: Optional[str]) -> S3ObjectInfo:
        """Simple upload for smaller files."""
        try:
            extra_args = {
                'StorageClass': storage_class.value
            }
            
            if metadata:
                extra_args['Metadata'] = metadata
            
            if content_type:
                extra_args['ContentType'] = content_type
            
            self.s3_client.upload_file(file_path, self.bucket_name, s3_key, ExtraArgs=extra_args)
            
            # Get object info
            response = self.s3_client.head_object(Bucket=self.bucket_name, Key=s3_key)
            
            return S3ObjectInfo(
                key=s3_key,
                bucket=self.bucket_name,
                size=response['ContentLength'],
                etag=response['ETag'].strip('"'),
                last_modified=response['LastModified'],
                storage_class=StorageClass(response.get('StorageClass', storage_class.value)),
                content_type=response.get('ContentType', 'application/octet-stream'),
                metadata=response.get('Metadata', {})
            )
            
        except Exception as e:
            self.error_handler.handle_error(
                e,
                context={
                    "operation": "simple_upload_file",
                    "file_path": file_path,
                    "s3_key": s3_key
                }
            )
            raise
    
    def _multipart_upload_file(self,
                             file_path: str,
                             s3_key: str,
                             storage_class: StorageClass,
                             metadata: Optional[Dict[str, str]],
                             content_type: Optional[str],
                             progress_callback: Optional[Callable[[UploadProgress], None]]) -> S3ObjectInfo:
        """Multipart upload for large files."""
        try:
            # Create multipart upload
            create_args = {
                'Bucket': self.bucket_name,
                'Key': s3_key,
                'StorageClass': storage_class.value
            }
            
            if metadata:
                create_args['Metadata'] = metadata
            
            if content_type:
                create_args['ContentType'] = content_type
            
            response = self.s3_client.create_multipart_upload(**create_args)
            upload_id = response['UploadId']
            
            # Initialize multipart upload manager
            multipart_upload = MultipartUpload(
                bucket=self.bucket_name,
                key=s3_key,
                upload_id=upload_id,
                part_size=self.default_part_size,
                max_concurrency=self.max_concurrency
            )
            
            # Set total size for progress tracking
            file_size = os.path.getsize(file_path)
            multipart_upload.progress.total_bytes = file_size
            
            # Upload parts
            with open(file_path, 'rb') as f:
                part_number = 1
                while True:
                    data = f.read(multipart_upload.part_size)
                    if not data:
                        break
                    
                    multipart_upload.upload_part(part_number, data)
                    
                    # Call progress callback if provided
                    if progress_callback:
                        progress_callback(multipart_upload.progress)
                    
                    part_number += 1
            
            # Complete upload
            result = multipart_upload.complete_upload()
            
            # Get object info
            response = self.s3_client.head_object(Bucket=self.bucket_name, Key=s3_key)
            
            return S3ObjectInfo(
                key=s3_key,
                bucket=self.bucket_name,
                size=response['ContentLength'],
                etag=response['ETag'].strip('"'),
                last_modified=response['LastModified'],
                storage_class=StorageClass(response.get('StorageClass', storage_class.value)),
                content_type=response.get('ContentType', 'application/octet-stream'),
                metadata=response.get('Metadata', {})
            )
            
        except Exception as e:
            self.error_handler.handle_error(
                e,
                context={
                    "operation": "multipart_upload_file",
                    "file_path": file_path,
                    "s3_key": s3_key
                }
            )
            raise
    
    @retry_with_backoff()
    def download_file(self, s3_key: str, file_path: str) -> S3ObjectInfo:
        """
        Download a file from S3.
        
        Args:
            s3_key: S3 object key
            file_path: Local file path
            
        Returns:
            S3ObjectInfo with download details
        """
        try:
            self.s3_client.download_file(self.bucket_name, s3_key, file_path)
            
            # Get object info
            response = self.s3_client.head_object(Bucket=self.bucket_name, Key=s3_key)
            
            return S3ObjectInfo(
                key=s3_key,
                bucket=self.bucket_name,
                size=response['ContentLength'],
                etag=response['ETag'].strip('"'),
                last_modified=response['LastModified'],
                storage_class=StorageClass(response.get('StorageClass', 'STANDARD')),
                content_type=response.get('ContentType', 'application/octet-stream'),
                metadata=response.get('Metadata', {})
            )
            
        except Exception as e:
            self.error_handler.handle_error(
                e,
                context={
                    "operation": "download_file",
                    "s3_key": s3_key,
                    "file_path": file_path
                }
            )
            raise
    
    @retry_with_backoff()
    def get_object_info(self, s3_key: str) -> S3ObjectInfo:
        """
        Get object information without downloading.
        
        Args:
            s3_key: S3 object key
            
        Returns:
            S3ObjectInfo with object details
        """
        try:
            response = self.s3_client.head_object(Bucket=self.bucket_name, Key=s3_key)
            
            return S3ObjectInfo(
                key=s3_key,
                bucket=self.bucket_name,
                size=response['ContentLength'],
                etag=response['ETag'].strip('"'),
                last_modified=response['LastModified'],
                storage_class=StorageClass(response.get('StorageClass', 'STANDARD')),
                content_type=response.get('ContentType', 'application/octet-stream'),
                metadata=response.get('Metadata', {})
            )
            
        except Exception as e:
            self.error_handler.handle_error(
                e,
                context={
                    "operation": "get_object_info",
                    "s3_key": s3_key
                }
            )
            raise
    
    @retry_with_backoff()
    def update_metadata(self, s3_key: str, metadata: Dict[str, str]) -> None:
        """
        Update object metadata.
        
        Args:
            s3_key: S3 object key
            metadata: New metadata
        """
        try:
            # Copy object to itself with new metadata
            self.s3_client.copy_object(
                Bucket=self.bucket_name,
                Key=s3_key,
                CopySource={'Bucket': self.bucket_name, 'Key': s3_key},
                Metadata=metadata,
                MetadataDirective='REPLACE'
            )
            
            self.logger.info(f"Updated metadata for {s3_key}")
            
        except Exception as e:
            self.error_handler.handle_error(
                e,
                context={
                    "operation": "update_metadata",
                    "s3_key": s3_key
                }
            )
            raise
    
    @retry_with_backoff()
    def delete_object(self, s3_key: str) -> None:
        """
        Delete an object from S3.
        
        Args:
            s3_key: S3 object key
        """
        try:
            self.s3_client.delete_object(Bucket=self.bucket_name, Key=s3_key)
            self.logger.info(f"Deleted object {s3_key}")
            
        except Exception as e:
            self.error_handler.handle_error(
                e,
                context={
                    "operation": "delete_object",
                    "s3_key": s3_key
                }
            )
            raise
    
    @retry_with_backoff()
    def list_objects(self, prefix: str = "", max_keys: int = 1000) -> List[S3ObjectInfo]:
        """
        List objects in the bucket.
        
        Args:
            prefix: Object key prefix
            max_keys: Maximum number of objects to return
            
        Returns:
            List of S3ObjectInfo objects
        """
        try:
            response = self.s3_client.list_objects_v2(
                Bucket=self.bucket_name,
                Prefix=prefix,
                MaxKeys=max_keys
            )
            
            objects = []
            for obj in response.get('Contents', []):
                objects.append(S3ObjectInfo(
                    key=obj['Key'],
                    bucket=self.bucket_name,
                    size=obj['Size'],
                    etag=obj['ETag'].strip('"'),
                    last_modified=obj['LastModified'],
                    storage_class=StorageClass(obj.get('StorageClass', 'STANDARD')),
                    content_type='application/octet-stream',
                    metadata={}
                ))
            
            return objects
            
        except Exception as e:
            self.error_handler.handle_error(
                e,
                context={
                    "operation": "list_objects",
                    "prefix": prefix
                }
            )
            raise
    
    def generate_presigned_url(self, 
                              s3_key: str, 
                              expiration: int = 3600,
                              method: str = 'GET') -> str:
        """
        Generate a presigned URL for an object.
        
        Args:
            s3_key: S3 object key
            expiration: URL expiration time in seconds
            method: HTTP method (GET, PUT, DELETE)
            
        Returns:
            Presigned URL
        """
        try:
            if method.upper() == 'GET':
                return self.s3_client.generate_presigned_url(
                    'get_object',
                    Params={'Bucket': self.bucket_name, 'Key': s3_key},
                    ExpiresIn=expiration
                )
            elif method.upper() == 'PUT':
                return self.s3_client.generate_presigned_url(
                    'put_object',
                    Params={'Bucket': self.bucket_name, 'Key': s3_key},
                    ExpiresIn=expiration
                )
            elif method.upper() == 'DELETE':
                return self.s3_client.generate_presigned_url(
                    'delete_object',
                    Params={'Bucket': self.bucket_name, 'Key': s3_key},
                    ExpiresIn=expiration
                )
            else:
                raise ValueError(f"Unsupported method: {method}")
                
        except Exception as e:
            self.error_handler.handle_error(
                e,
                context={
                    "operation": "generate_presigned_url",
                    "s3_key": s3_key,
                    "method": method
                }
            )
            raise