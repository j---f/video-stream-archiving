from aws_cdk import (
    Stack,
    RemovalPolicy,
    CfnOutput,
    CfnParameter,
    CfnTag
)
from aws_cdk import aws_iam as iam
from constructs import Construct

from .storage_stack import StorageStack
from .compute_stack import ComputeStack
from .database_stack import DatabaseStack
from .eventbridge_stack import EventBridgeStack
from .security_stack import SecurityStack
from .monitoring_stack import MonitoringStack
from .configuration_stack import ConfigurationStack


class VideoArchivingMainStack(Stack):
    """
    Main stack for the Live Video Stream Archiving System.
    Orchestrates all nested stacks and manages cross-stack dependencies.
    """

    def __init__(self, scope: Construct, construct_id: str, 
                 environment_name: str = "dev", **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        # Stack parameters
        self.environment_name = environment_name
        
        # Add tags to all resources
        self._add_stack_tags()

        # Initialize nested stacks in dependency order
        self._create_nested_stacks()

        # Create stack outputs
        self._create_stack_outputs()

    def _add_stack_tags(self):
        """Add standard tags to all resources in the stack"""
        tags = {
            "Project": "VideoStreamArchiving",
            "Environment": self.environment_name,
            "ManagedBy": "AWS CDK",
            "Owner": "Video Archiving Team"
        }

        for key, value in tags.items():
            cdk.Tags.of(self).add(key, value)

    def _create_nested_stacks(self):
        """Create all nested stacks in dependency order"""

        # 1. Security Stack (foundational - provides KMS keys, IAM roles)
        self.security_stack = SecurityStack(
            self,
            f"{self.environment_name.title()}SecurityStack",
            environment_name=self.environment_name,
            description="Security stack with KMS keys and IAM roles"
        )

        # 2. Storage Stack (depends on Security for KMS keys)
        self.storage_stack = StorageStack(
            self,
            f"{self.environment_name.title()}StorageStack",
            environment_name=self.environment_name,
            encryption_key=self.security_stack.video_encryption_key,
            backup_region=self.node.try_get_context("video_archiving.backup_region"),
            enable_cross_region_replication=self.node.try_get_context("video_archiving.enable_cross_region_replication"),
            description="Storage stack with S3 buckets and lifecycle policies"
        )

        # 3. Database Stack (depends on Security for KMS keys)
        self.database_stack = DatabaseStack(
            self,
            f"{self.environment_name.title()}DatabaseStack",
            environment_name=self.environment_name,
            encryption_key=self.security_stack.database_encryption_key,
            description="Database stack with DynamoDB tables and indexes"
        )

        # 4. Configuration Stack (depends on Security for KMS)
        self.configuration_stack = ConfigurationStack(
            self,
            f"{self.environment_name.title()}ConfigurationStack",
            environment_name=self.environment_name,
            encryption_key=self.security_stack.config_encryption_key,
            description="Configuration management stack with Parameter Store and Secrets Manager"
        )

        # 5. Compute Stack (depends on Security, Storage, Database)
        self.compute_stack = ComputeStack(
            self,
            f"{self.environment_name.title()}ComputeStack",
            environment_name=self.environment_name,
            video_bucket=self.storage_stack.video_bucket,
            metadata_table=self.database_stream.stream_metadata_table,
            recordings_table=self.database_stream.recording_sessions_table,
            config_table=self.database_stream.channel_config_table,
            ingestion_role=self.security_stack.ingestion_role,
            processing_role=self.security_stack.processing_role,
            description="Compute stack with Lambda functions for video processing"
        )

        # 6. EventBridge Stack (depends on Compute for Lambda targets)
        self.eventbridge_stack = EventBridgeStack(
            self,
            f"{self.environment_name.title()}EventBridgeStack",
            environment_name=self.environment_name,
            stream_detection_lambda=self.compute_stack.stream_detection_lambda,
            video_ingestion_lambda=self.compute_stack.video_ingestion_lambda,
            metadata_extraction_lambda=self.compute_stack.metadata_extraction_lambda,
            error_handling_lambda=self.compute_stack.error_handling_lambda,
            storage_tiering_lambda=self.compute_stack.storage_tiering_lambda,
            dead_letter_queue=self.compute_stack.dead_letter_queue,
            description="EventBridge stack with rules and schedules for orchestration"
        )

        # 7. Monitoring Stack (depends on all other stacks)
        self.monitoring_stack = MonitoringStack(
            self,
            f"{self.environment_name.title()}MonitoringStack",
            environment_name=self.environment_name,
            alert_email=self.node.try_get_context("video_archiving.alert_email"),
            monitoring_enabled=self.node.try_get_context("video_archiving.monitoring_enabled"),
            # Pass resources to monitor
            video_bucket=self.storage_stack.video_bucket,
            metadata_table=self.database_stream.stream_metadata_table,
            stream_detection_lambda=self.compute_stack.stream_detection_lambda,
            video_ingestion_lambda=self.compute_stack.video_ingestion_lambda,
            metadata_extraction_lambda=self.compute_stack.metadata_extraction_lambda,
            description="Monitoring stack with CloudWatch, alarms, and X-Ray tracing"
        )

    def _create_stack_outputs(self):
        """Create stack outputs for important resources"""
        
        CfnOutput(
            self,
            "VideoStorageBucketName",
            value=self.storage_stack.video_bucket.bucket_name,
            description="Name of the primary S3 bucket for video storage",
            export_name=f"{self.environment_name}-VideoStorageBucket"
        )

        CfnOutput(
            self,
            "StreamMetadataTableName",
            value=self.database_stream.stream_metadata_table.table_name,
            description="Name of the DynamoDB table for stream metadata",
            export_name=f"{self.environment_name}-StreamMetadataTable"
        )

        CfnOutput(
            self,
            "RecordingSessionsTableName",
            value=self.database_stream.recording_sessions_table.table_name,
            description="Name of the DynamoDB table for recording sessions",
            export_name=f"{self.environment_name}-RecordingSessionsTable"
        )

        CfnOutput(
            self,
            "ChannelConfigTableName",
            value=self.database_stream.channel_config_table.table_name,
            description="Name of the DynamoDB table for channel configurations",
            export_name=f"{self.environment_name}-ChannelConfigTable"
        )

        CfnOutput(
            self,
            "StreamDetectionLambdaArn",
            value=self.compute_stack.stream_detection_lambda.function_arn,
            description="ARN of the stream detection Lambda function",
            export_name=f"{self.environment_name}-StreamDetectionLambda"
        )

        CfnOutput(
            self,
            "VideoIngestionLambdaArn",
            value=self.compute_stack.video_ingestion_lambda.function_arn,
            description="ARN of the video ingestion Lambda function",
            export_name=f"{self.environment_name}-VideoIngestionLambda"
        )

        CfnOutput(
            self,
            "VideoEncryptionKeyId",
            value=self.security_stack.video_encryption_key.key_id,
            description="KMS Key ID for video encryption",
            export_name=f"{self.environment_name}-VideoEncryptionKey"
        )

        CfnOutput(
            self,
            "ApiGatewayUrl",
            value=self.compute_stack.api_gateway.url,
            description="URL of the API Gateway for video stream ingestion",
            export_name=f"{self.environment_name}-ApiGatewayUrl"
        )

        CfnOutput(
            self,
            "EventBridgeBusName",
            value=self.eventbridge_stack.event_bus.event_bus_name,
            description="Name of the EventBridge bus for video archiving events",
            export_name=f"{self.environment_name}-EventBridgeBus"
        )

        CfnOutput(
            self,
            "AlarmTopicArn",
            value=self.monitoring_stack.alarm_topic.topic_arn,
            description="ARN of the SNS topic for alarm notifications",
            export_name=f"{self.environment_name}-AlarmTopic"
        )