from aws_cdk import (
    Stack,
    RemovalPolicy,
    aws_dynamodb as dynamodb,
    CfnOutput,
    Duration
)
from constructs import Construct


class DatabaseStack(Stack):
    """
    Database stack providing DynamoDB tables for metadata management.
    Includes tables for stream metadata, recording sessions, and channel configurations.
    """

    def __init__(self, scope: Construct, construct_id: str, 
                 environment_name: str = "dev",
                 encryption_key=None,
                 **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        self.environment_name = environment_name
        self.encryption_key = encryption_key
        
        # Create DynamoDB tables
        self._create_dynamodb_tables()

    def _create_dynamodb_tables(self):
        """Create DynamoDB tables with appropriate configurations"""

        # Stream metadata table
        self.stream_metadata_table = dynamodb.Table(
            self,
            "StreamMetadataTable",
            table_name=f"stream-metadata-{self.environment_name}",
            partition_key=dynamodb.Attribute(
                name="stream_id",
                type=dynamodb.AttributeType.STRING
            ),
            sort_key=dynamodb.Attribute(
                name="platform_type",
                type=dynamodb.AttributeType.STRING
            ),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            encryption=dynamodb.TableEncryption.CUSTOMER_MANAGED,
            encryption_key=self.encryption_key,
            point_in_time_recovery=True,
            removal_policy=RemovalPolicy.RETAIN if self.environment_name == "prod" else RemovalPolicy.DESTROY,
            stream=dynamodb.StreamViewType.NEW_AND_OLD_IMAGES,
            global_secondary_indexes=[
                dynamodb.GlobalSecondaryIndexProps(
                    index_name="channel-streams-index",
                    partition_key=dynamodb.Attribute(
                        name="channel_id",
                        type=dynamodb.AttributeType.STRING
                    ),
                    sort_key=dynamodb.Attribute(
                        name="started_at",
                        type=dynamodb.AttributeType.STRING
                    ),
                    projection_type=dynamodb.ProjectionType.ALL
                ),
                dynamodb.GlobalSecondaryIndexProps(
                    index_name="time-based-index",
                    partition_key=dynamodb.Attribute(
                        name="started_at",
                        type=dynamodb.AttributeType.STRING
                    ),
                    projection_type=dynamodb.ProjectionType.ALL
                ),
                dynamodb.GlobalSecondaryIndexProps(
                    index_name="platform-index",
                    partition_key=dynamodb.Attribute(
                        name="platform_type",
                        type=dynamodb.AttributeType.STRING
                    ),
                    sort_key=dynamodb.Attribute(
                        name="started_at",
                        type=dynamodb.AttributeType.STRING
                    ),
                    projection_type=dynamodb.ProjectionType.ALL
                ),
                dynamodb.GlobalSecondaryIndexProps(
                    index_name="status-index",
                    partition_key=dynamodb.Attribute(
                        name="status",
                        type=dynamodb.AttributeType.STRING
                    ),
                    sort_key=dynamodb.Attribute(
                        name="started_at",
                        type=dynamodb.AttributeType.STRING
                    ),
                    projection_type=dynamodb.ProjectionType.ALL
                )
            ],
            time_to_live_attribute="ttl_timestamp"  # Auto-delete old records
        )

        # Recording sessions table
        self.recording_sessions_table = dynamodb.Table(
            self,
            "RecordingSessionsTable",
            table_name=f"recording-sessions-{self.environment_name}",
            partition_key=dynamodb.Attribute(
                name="recording_id",
                type=dynamodb.AttributeType.STRING
            ),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            encryption=dynamodb.TableEncryption.CUSTOMER_MANAGED,
            encryption_key=self.encryption_key,
            point_in_time_recovery=True,
            removal_policy=RemovalPolicy.RETAIN if self.environment_name == "prod" else RemovalPolicy.DESTROY,
            stream=dynamodb.StreamViewType.NEW_AND_OLD_IMAGES,
            global_secondary_indexes=[
                dynamodb.GlobalSecondaryIndexProps(
                    index_name="stream-recordings-index",
                    partition_key=dynamodb.Attribute(
                        name="stream_id",
                        type=dynamodb.AttributeType.STRING
                    ),
                    sort_key=dynamodb.Attribute(
                        name="platform_type",
                        type=dynamodb.AttributeType.STRING
                    ),
                    projection_type=dynamodb.ProjectionType.ALL
                ),
                dynamodb.GlobalSecondaryIndexProps(
                    index_name="status-index",
                    partition_key=dynamodb.Attribute(
                        name="status",
                        type=dynamodb.AttributeType.STRING
                    ),
                    sort_key=dynamodb.Attribute(
                        name="created_at",
                        type=dynamodb.AttributeType.STRING
                    ),
                    projection_type=dynamodb.ProjectionType.ALL
                ),
                dynamodb.GlobalSecondaryIndexProps(
                    index_name="created-time-index",
                    partition_key=dynamodb.Attribute(
                        name="created_at",
                        type=dynamodb.AttributeType.STRING
                    ),
                    projection_type=dynamodb.ProjectionType.ALL
                ),
                dynamodb.GlobalSecondaryIndexProps(
                    index_name="platform-status-index",
                    partition_key=dynamodb.Attribute(
                        name="platform_type",
                        type=dynamodb.AttributeType.STRING
                    ),
                    sort_key=dynamodb.Attribute(
                        name="status",
                        type=dynamodb.AttributeType.STRING
                    ),
                    projection_type=dynamodb.ProjectionType.ALL
                )
            ],
            time_to_live_attribute="ttl_timestamp"
        )

        # Channel monitoring configuration table
        self.channel_config_table = dynamodb.Table(
            self,
            "ChannelConfigTable",
            table_name=f"channel-monitoring-config-{self.environment_name}",
            partition_key=dynamodb.Attribute(
                name="config_id",
                type=dynamodb.AttributeType.STRING
            ),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            encryption=dynamodb.TableEncryption.CUSTOMER_MANAGED,
            encryption_key=self.encryption_key,
            point_in_time_recovery=True,
            removal_policy=RemovalPolicy.RETAIN if self.environment_name == "prod" else RemovalPolicy.DESTROY,
            stream=dynamodb.StreamViewType.NEW_AND_OLD_IMAGES,
            global_secondary_indexes=[
                dynamodb.GlobalSecondaryIndexProps(
                    index_name="channel-id-index",
                    partition_key=dynamodb.Attribute(
                        name="channel_id",
                        type=dynamodb.AttributeType.STRING
                    ),
                    projection_type=dynamodb.ProjectionType.ALL
                ),
                dynamodb.GlobalSecondaryIndexProps(
                    index_name="platform-index",
                    partition_key=dynamodb.Attribute(
                        name="platform_type",
                        type=dynamodb.AttributeType.STRING
                    ),
                    sort_key=dynamodb.Attribute(
                        name="monitoring_status",
                        type=dynamodb.AttributeType.STRING
                    ),
                    projection_type=dynamodb.ProjectionType.ALL
                ),
                dynamodb.GlobalSecondaryIndexProps(
                    index_name="active-configs-index",
                    partition_key=dynamodb.Attribute(
                        name="monitoring_status",
                        type=dynamodb.AttributeType.STRING
                    ),
                    sort_key=dynamodb.Attribute(
                        name="updated_at",
                        type=dynamodb.AttributeType.STRING
                    ),
                    projection_type=dynamodb.ProjectionType.ALL
                ),
                dynamodb.GlobalSecondaryIndexProps(
                    index_name="importance-index",
                    partition_key=dynamodb.Attribute(
                        name="platform_type",
                        type=dynamodb.AttributeType.STRING
                    ),
                    sort_key=dynamodb.Attribute(
                        name="importance_score",
                        type=dynamodb.AttributeType.NUMBER
                    ),
                    projection_type=dynamodb.ProjectionType.ALL
                )
            ]
        )

        # Active recordings table (for quick lookup of currently recording streams)
        self.active_recordings_table = dynamodb.Table(
            self,
            "ActiveRecordingsTable",
            table_name=f"active-recordings-{self.environment_name}",
            partition_key=dynamodb.Attribute(
                name="stream_id",
                type=dynamodb.AttributeType.STRING
            ),
            sort_key=dynamodb.Attribute(
                name="platform_type",
                type=dynamodb.AttributeType.STRING
            ),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            encryption=dynamodb.TableEncryption.CUSTOMER_MANAGED,
            encryption_key=self.encryption_key,
            point_in_time_recovery=True,
            removal_policy=RemovalPolicy.RETAIN if self.environment_name == "prod" else RemovalPolicy.DESTROY,
            stream=dynamodb.StreamViewType.NEW_AND_OLD_IMAGES,
            global_secondary_indexes=[
                dynamodb.GlobalSecondaryIndexProps(
                    index_name="platform-active-index",
                    partition_key=dynamodb.Attribute(
                        name="platform_type",
                        type=dynamodb.AttributeType.STRING
                    ),
                    sort_key=dynamodb.Attribute(
                        name="started_at",
                        type=dynamodb.AttributeType.STRING
                    ),
                    projection_type=dynamodb.ProjectionType.ALL
                ),
                dynamodb.GlobalSecondaryIndexProps(
                    index_name="started-time-index",
                    partition_key=dynamodb.Attribute(
                        name="started_at",
                        type=dynamodb.AttributeType.STRING
                    ),
                    projection_type=dynamodb.ProjectionType.ALL
                )
            ],
            time_to_live_attribute="recording_ttl"  # Auto-cleanup if recording stops
        )

        # Error log table for tracking processing errors
        self.error_log_table = dynamodb.Table(
            self,
            "ErrorLogTable",
            table_name=f"error-log-{self.environment_name}",
            partition_key=dynamodb.Attribute(
                name="error_id",
                type=dynamodb.AttributeType.STRING
            ),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            encryption=dynamodb.TableEncryption.CUSTOMER_MANAGED,
            encryption_key=self.encryption_key,
            point_in_time_recovery=True,
            removal_policy=RemovalPolicy.RETAIN if self.environment_name == "prod" else RemovalPolicy.DESTROY,
            global_secondary_indexes=[
                dynamodb.GlobalSecondaryIndexProps(
                    index_name="error-type-index",
                    partition_key=dynamodb.Attribute(
                        name="error_type",
                        type=dynamodb.AttributeType.STRING
                    ),
                    sort_key=dynamodb.Attribute(
                        name="timestamp",
                        type=dynamodb.AttributeType.STRING
                    ),
                    projection_type=dynamodb.ProjectionType.ALL
                ),
                dynamodb.GlobalSecondaryIndexProps(
                    index_name="component-index",
                    partition_key=dynamodb.Attribute(
                        name="component",
                        type=dynamodb.AttributeType.STRING
                    ),
                    sort_key=dynamodb.Attribute(
                        name="timestamp",
                        type=dynamodb.AttributeType.STRING
                    ),
                    projection_type=dynamodb.ProjectionType.ALL
                ),
                dynamodb.GlobalSecondaryIndexProps(
                    index_name="timestamp-index",
                    partition_key=dynamodb.Attribute(
                        name="timestamp",
                        type=dynamodb.AttributeType.STRING
                    ),
                    projection_type=dynamodb.ProjectionType.ALL
                )
            ],
            time_to_live_attribute="error_ttl"  # Auto-delete old errors after 30 days
        )

        # Configuration change history table for audit trail
        self.config_history_table = dynamodb.Table(
            self,
            "ConfigHistoryTable",
            table_name=f"config-change-history-{self.environment_name}",
            partition_key=dynamodb.Attribute(
                name="change_id",
                type=dynamodb.AttributeType.STRING
            ),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            encryption=dynamodb.TableEncryption.CUSTOMER_MANAGED,
            encryption_key=self.encryption_key,
            point_in_time_recovery=True,
            removal_policy=RemovalPolicy.RETAIN if self.environment_name == "prod" else RemovalPolicy.DESTROY,
            global_secondary_indexes=[
                dynamodb.GlobalSecondaryIndexProps(
                    index_name="config-id-index",
                    partition_key=dynamodb.Attribute(
                        name="config_id",
                        type=dynamodb.AttributeType.STRING
                    ),
                    sort_key=dynamodb.Attribute(
                        name="timestamp",
                        type=dynamodb.AttributeType.STRING
                    ),
                    projection_type=dynamodb.ProjectionType.ALL
                ),
                dynamodb.GlobalSecondaryIndexProps(
                    index_name="action-index",
                    partition_key=dynamodb.Attribute(
                        name="action",
                        type=dynamodb.AttributeType.STRING
                    ),
                    sort_key=dynamodb.Attribute(
                        name="timestamp",
                        type=dynamodb.AttributeType.STRING
                    ),
                    projection_type=dynamodb.ProjectionType.ALL
                ),
                dynamodb.GlobalSecondaryIndexProps(
                    index_name="timestamp-index",
                    partition_key=dynamodb.Attribute(
                        name="timestamp",
                        type=dynamodb.AttributeType.STRING
                    ),
                    projection_type=dynamodb.ProjectionType.ALL
                )
            ]
        )

        # Create outputs for all tables
        self._create_table_outputs()

    def _create_table_outputs(self):
        """Create CloudFormation outputs for all tables"""

        tables = [
            ("StreamMetadataTableName", self.stream_metadata_table.table_name, "Stream metadata table"),
            ("RecordingSessionsTableName", self.recording_sessions_table.table_name, "Recording sessions table"),
            ("ChannelConfigTableName", self.channel_config_table.table_name, "Channel configuration table"),
            ("ActiveRecordingsTableName", self.active_recordings_table.table_name, "Active recordings table"),
            ("ErrorLogTableName", self.error_log_table.table_name, "Error log table"),
            ("ConfigHistoryTableName", self.config_history_table.table_name, "Configuration history table")
        ]

        for output_id, table_name, description in tables:
            CfnOutput(
                self,
                output_id,
                value=table_name,
                description=description,
                export_name=f"{self.environment_name}-{output_id}"
            )