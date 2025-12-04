from aws_cdk import (
    Stack,
    RemovalPolicy,
    aws_events as events,
    aws_events_targets as targets,
    aws_sqs as sqs,
    aws_iam as iam,
    CfnOutput,
    Duration
)
from constructs import Construct


class EventBridgeStack(Stack):
    """
    EventBridge stack providing event routing and scheduling for the video archiving system.
    Includes scheduled rules, event routing between Lambda functions, and dead-letter queue configuration.
    """

    def __init__(self, scope: Construct, construct_id: str, 
                 environment_name: str = "dev",
                 stream_detection_lambda=None,
                 video_ingestion_lambda=None,
                 metadata_extraction_lambda=None,
                 error_handling_lambda=None,
                 storage_tiering_lambda=None,
                 dead_letter_queue=None,
                 **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        self.environment_name = environment_name
        self.stream_detection_lambda = stream_detection_lambda
        self.video_ingestion_lambda = video_ingestion_lambda
        self.metadata_extraction_lambda = metadata_extraction_lambda
        self.error_handling_lambda = error_handling_lambda
        self.storage_tiering_lambda = storage_tiering_lambda
        self.dead_letter_queue = dead_letter_queue
        
        # Create EventBridge resources
        self._create_event_bus()
        self._create_scheduled_rules()
        self._create_event_routing_rules()
        self._create_error_handling_rules()

    def _create_event_bus(self):
        """Create custom EventBridge bus for video archiving events"""

        self.event_bus = events.EventBus(
            self,
            "VideoArchivingEventBus",
            event_bus_name=f"video-archiving-events-{self.environment_name}",
            description="Event bus for video archiving system events"
        )

        # Create archive for the event bus
        events.Archive(
            self,
            "VideoArchivingEventArchive",
            event_bus=self.event_bus,
            archive_name=f"video-archiving-archive-{self.environment_name}",
            description="Archive for video archiving events",
            retention_period=Duration.days(30),
            event_pattern=events.EventPattern(
                source=["video.archiving.*"]
            )
        )

    def _create_scheduled_rules(self):
        """Create scheduled EventBridge rules for periodic tasks"""

        # Stream monitoring schedule - runs every minute
        self.stream_monitoring_rule = events.Rule(
            self,
            "StreamMonitoringRule",
            rule_name=f"stream-monitoring-schedule-{self.environment_name}",
            description="Schedule for periodic stream monitoring",
            schedule=events.Schedule.rate(Duration.minutes(1)),
            event_bus=self.event_bus,
            targets=[
                targets.LambdaFunction(
                    self.stream_detection_lambda,
                    retry_attempts=3,
                    max_event_age=Duration.minutes(5),
                    dead_letter_queue=self.dead_letter_queue
                )
            ]
        )

        # Storage tiering schedule - runs every 6 hours
        self.storage_tiering_rule = events.Rule(
            self,
            "StorageTieringRule",
            rule_name=f"storage-tiering-schedule-{self.environment_name}",
            description="Schedule for intelligent storage tiering",
            schedule=events.Schedule.rate(Duration.hours(6)),
            event_bus=self.event_bus,
            targets=[
                targets.LambdaFunction(
                    self.storage_tiering_lambda,
                    retry_attempts=3,
                    max_event_age=Duration.minutes(15),
                    dead_letter_queue=self.dead_letter_queue
                )
            ]
        )

        # Cleanup schedule - runs daily at 2 AM UTC
        self.cleanup_rule = events.Rule(
            self,
            "CleanupRule",
            rule_name=f"cleanup-schedule-{self.environment_name}",
            description="Schedule for daily cleanup tasks",
            schedule=events.Schedule.cron(
                minute="0",
                hour="2",
                month="*",
                week_day="*",
                year="*"
            ),
            event_bus=self.event_bus,
            targets=[
                targets.LambdaFunction(
                    self.error_handling_lambda,
                    retry_attempts=2,
                    max_event_age=Duration.minutes(30),
                    dead_letter_queue=self.dead_letter_queue
                )
            ]
        )

        # Health check schedule - runs every 5 minutes
        self.health_check_rule = events.Rule(
            self,
            "HealthCheckRule",
            rule_name=f"health-check-schedule-{self.environment_name}",
            description="Schedule for system health checks",
            schedule=events.Schedule.rate(Duration.minutes(5)),
            event_bus=self.event_bus,
            targets=[
                targets.LambdaFunction(
                    self.error_handling_lambda,
                    retry_attempts=1,
                    max_event_age=Duration.minutes(2)
                )
            ]
        )

        # Configuration validation schedule - runs every hour
        self.config_validation_rule = events.Rule(
            self,
            "ConfigValidationRule",
            rule_name=f"config-validation-schedule-{self.environment_name}",
            description="Schedule for configuration validation",
            schedule=events.Schedule.rate(Duration.hours(1)),
            event_bus=self.event_bus,
            targets=[
                targets.LambdaFunction(
                    self.stream_detection_lambda,
                    retry_attempts=2,
                    max_event_age=Duration.minutes(10),
                    dead_letter_queue=self.dead_letter_queue
                )
            ]
        )

    def _create_event_routing_rules(self):
        """Create EventBridge rules for routing events between Lambda functions"""

        # Rule: Stream Started -> Start Recording
        self.stream_started_rule = events.Rule(
            self,
            "StreamStartedRule",
            rule_name=f"stream-started-{self.environment_name}",
            description="Trigger video recording when stream starts",
            event_bus=self.event_bus,
            event_pattern=events.EventPattern(
                source=["video.archiving.discovery"],
                detail_type=["Stream Started"]
            ),
            targets=[
                targets.LambdaFunction(
                    self.video_ingestion_lambda,
                    retry_attempts=3,
                    max_event_age=Duration.minutes(5),
                    dead_letter_queue=self.dead_letter_queue
                )
            ]
        )

        # Rule: Recording Completed -> Metadata Extraction
        self.recording_completed_rule = events.Rule(
            self,
            "RecordingCompletedRule",
            rule_name=f"recording-completed-{self.environment_name}",
            description="Trigger metadata extraction when recording completes",
            event_bus=self.event_bus,
            event_pattern=events.EventPattern(
                source=["video.archiving.recording"],
                detail_type=["Recording Completed"]
            ),
            targets=[
                targets.LambdaFunction(
                    self.metadata_extraction_lambda,
                    retry_attempts=3,
                    max_event_age=Duration.minutes(10),
                    dead_letter_queue=self.dead_letter_queue
                )
            ]
        )

        # Rule: Metadata Extracted -> Storage Tiering
        self.metadata_extracted_rule = events.Rule(
            self,
            "MetadataExtractedRule",
            rule_name=f"metadata-extracted-{self.environment_name}",
            description="Trigger storage tiering after metadata extraction",
            event_bus=self.event_bus,
            event_pattern=events.EventPattern(
                source=["video.archiving.processing"],
                detail_type=["Metadata Extracted"]
            ),
            targets=[
                targets.LambdaFunction(
                    self.storage_tiering_lambda,
                    retry_attempts=2,
                    max_event_age=Duration.minutes(15),
                    dead_letter_queue=self.dead_letter_queue
                )
            ]
        )

        # Rule: Webhook Received -> Stream Detection
        self.webhook_received_rule = events.Rule(
            self,
            "WebhookReceivedRule",
            rule_name=f"webhook-received-{self.environment_name}",
            description="Process webhook events from video platforms",
            event_bus=self.event_bus,
            event_pattern=events.EventPattern(
                source=["video.archiving.webhook"],
                detail_type=["Webhook Received"]
            ),
            targets=[
                targets.LambdaFunction(
                    self.stream_detection_lambda,
                    retry_attempts=3,
                    max_event_age=Duration.minutes(2),
                    dead_letter_queue=self.dead_letter_queue
                )
            ]
        )

        # Rule: High Priority Stream -> Priority Queue
        self.high_priority_rule = events.Rule(
            self,
            "HighPriorityRule",
            rule_name=f"high-priority-stream-{self.environment_name}",
            description="Route high priority streams to priority processing",
            event_bus=self.event_bus,
            event_pattern=events.EventPattern(
                source=["video.archiving.discovery"],
                detail_type=["Stream Started"],
                detail={
                    "importance_score": [{"numeric": [">=", 0.8]}]
                }
            ),
            targets=[
                targets.SqsQueue(
                    self.priority_queue,
                    message_group_id="high-priority"
                )
            ]
        )

        # Rule: Configuration Changed -> Validation
        self.config_changed_rule = events.Rule(
            self,
            "ConfigChangedRule",
            rule_name=f"config-changed-{self.environment_name}",
            description="Validate configuration changes",
            event_bus=self.event_bus,
            event_pattern=events.EventPattern(
                source=["video.archiving.configuration"],
                detail_type=["Configuration Changed"]
            ),
            targets=[
                targets.LambdaFunction(
                    self.stream_detection_lambda,
                    retry_attempts=2,
                    max_event_age=Duration.minutes(5),
                    dead_letter_queue=self.dead_letter_queue
                )
            ]
        )

    def _create_error_handling_rules(self):
        """Create EventBridge rules for error handling and recovery"""

        # Rule: Recording Error -> Error Handler
        self.recording_error_rule = events.Rule(
            self,
            "RecordingErrorRule",
            rule_name=f"recording-error-{self.environment_name}",
            description="Handle recording errors",
            event_bus=self.event_bus,
            event_pattern=events.EventPattern(
                source=["video.archiving.recording"],
                detail_type=["Recording Error"]
            ),
            targets=[
                targets.LambdaFunction(
                    self.error_handling_lambda,
                    retry_attempts=1,
                    max_event_age=Duration.minutes(5)
                )
            ]
        )

        # Rule: Processing Error -> Error Handler
        self.processing_error_rule = events.Rule(
            self,
            "ProcessingErrorRule",
            rule_name=f"processing-error-{self.environment_name}",
            description="Handle processing errors",
            event_bus=self.event_bus,
            event_pattern=events.EventPattern(
                source=["video.archiving.processing"],
                detail_type=["Processing Error"]
            ),
            targets=[
                targets.LambdaFunction(
                    self.error_handling_lambda,
                    retry_attempts=1,
                    max_event_age=Duration.minutes(5)
                )
            ]
        )

        # Rule: Lambda Timeout -> Error Handler
        self.lambda_timeout_rule = events.Rule(
            self,
            "LambdaTimeoutRule",
            rule_name=f"lambda-timeout-{self.environment_name}",
            description="Handle Lambda function timeouts",
            event_bus=self.event_bus,
            event_pattern=events.EventPattern(
                source=["aws.lambda"],
                detail_type=["AWS API Call via CloudTrail"],
                detail={
                    "eventSource": ["lambda.amazonaws.com"],
                    "errorCode": ["Timeout"]
                }
            ),
            targets=[
                targets.LambdaFunction(
                    self.error_handling_lambda,
                    retry_attempts=1,
                    max_event_age=Duration.minutes(5)
                )
            ]
        )

        # Rule: DLQ Message -> Error Handler
        self.dlq_message_rule = events.Rule(
            self,
            "DLQMessageRule",
            rule_name=f"dlq-message-{self.environment_name}",
            description="Handle messages in dead letter queue",
            event_bus=self.event_bus,
            event_pattern=events.EventPattern(
                source=["aws.sqs"],
                detail_type=["SQS Message"],
                detail={
                    "queueName": [f"video-dead-letter-queue-{self.environment_name}"]
                }
            ),
            targets=[
                targets.LambdaFunction(
                    self.error_handling_lambda,
                    retry_attempts=1,
                    max_event_age=Duration.minutes(10)
                )
            ]
        )

        # Rule: Critical System Error -> Immediate Alert
        self.critical_error_rule = events.Rule(
            self,
            "CriticalErrorRule",
            rule_name=f"critical-error-{self.environment_name}",
            description="Handle critical system errors with immediate alerting",
            event_bus=self.event_bus,
            event_pattern=events.EventPattern(
                source=["video.archiving.*"],
                detail_type=["Critical Error"],
                detail={
                    "severity": ["CRITICAL"]
                }
            ),
            targets=[
                targets.LambdaFunction(
                    self.error_handling_lambda,
                    retry_attempts=3,
                    max_event_age=Duration.minutes(1)
                )
            ]
        )

    def _create_rule_outputs(self):
        """Create CloudFormation outputs for EventBridge rules"""

        rules = [
            ("EventBusName", self.event_bus.event_bus_name, "Event bus name"),
            ("StreamMonitoringRuleArn", self.stream_monitoring_rule.rule_arn, "Stream monitoring rule"),
            ("StorageTieringRuleArn", self.storage_tiering_rule.rule_arn, "Storage tiering rule"),
            ("StreamStartedRuleArn", self.stream_started_rule.rule_arn, "Stream started rule"),
            ("RecordingCompletedRuleArn", self.recording_completed_rule.rule_arn, "Recording completed rule"),
            ("RecordingErrorRuleArn", self.recording_error_rule.rule_arn, "Recording error rule")
        ]

        for output_id, rule_arn, description in rules:
            CfnOutput(
                self,
                output_id,
                value=rule_arn,
                description=description,
                export_name=f"{self.environment_name}-{output_id}"
            )