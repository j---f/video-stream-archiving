from aws_cdk import (
    Stack,
    RemovalPolicy,
    aws_cloudwatch as cloudwatch,
    aws_sns as sns,
    aws_iam as iam,
    aws_logs as logs,
    aws_s3 as s3,
    aws_dynamodb as dynamodb,
    aws_lambda as _lambda,
    CfnOutput,
    Duration,
    Size
)
from constructs import Construct


class MonitoringStack(Stack):
    """
    Monitoring stack providing CloudWatch, alarms, and X-Ray tracing for the video archiving system.
    Includes comprehensive monitoring, alerting, and observability features.
    """

    def __init__(self, scope: Construct, construct_id: str, 
                 environment_name: str = "dev",
                 alert_email: str = "alerts@example.com",
                 monitoring_enabled: bool = True,
                 video_bucket=None,
                 metadata_table=None,
                 stream_detection_lambda=None,
                 video_ingestion_lambda=None,
                 metadata_extraction_lambda=None,
                 **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        self.environment_name = environment_name
        self.alert_email = alert_email
        self.monitoring_enabled = monitoring_enabled
        self.video_bucket = video_bucket
        self.metadata_table = metadata_table
        self.stream_detection_lambda = stream_detection_lambda
        self.video_ingestion_lambda = video_ingestion_lambda
        self.metadata_extraction_lambda = metadata_extraction_lambda
        
        if self.monitoring_enabled:
            # Create monitoring resources
            self._create_alarm_topic()
            self._create_log_groups()
            self._create_cloudwatch_alarms()
            self._create_dashboards()
            self._create_custom_metrics()

    def _create_alarm_topic(self):
        """Create SNS topic for alarm notifications"""

        self.alarm_topic = sns.Topic(
            self,
            "AlarmTopic",
            topic_name=f"video-archiving-alerts-{self.environment_name}",
            display_name=f"Video Archiving Alerts - {self.environment_name.title()}",
            removal_policy=RemovalPolicy.RETAIN if self.environment_name == "prod" else RemovalPolicy.DESTROY
        )

        # Subscribe email address to alerts
        if self.alert_email and self.alert_email != "alerts@example.com":
            sns.Subscription(
                self,
                "AlarmEmailSubscription",
                topic=self.alarm_topic,
                protocol=sns.SubscriptionProtocol.EMAIL,
                endpoint=self.alert_email
            )

        # Create policy for alarm notifications
        self.alarm_topic.add_to_resource_policy(
            iam.PolicyStatement(
                effect=iam.Effect.ALLOW,
                principals=[iam.ServicePrincipal("cloudwatch.amazonaws.com")],
                actions=["sns:Publish"],
                resources=[self.alarm_topic.topic_arn]
            )
        )

    def _create_log_groups(self):
        """Create CloudWatch Log Groups for Lambda functions"""

        # Log group for stream detection Lambda
        self.stream_detection_log_group = logs.LogGroup(
            self,
            "StreamDetectionLogGroup",
            log_group_name=f"/aws/lambda/video-stream-detection-{self.environment_name}",
            retention=logs.RetentionDays.ONE_MONTH,
            removal_policy=RemovalPolicy.RETAIN if self.environment_name == "prod" else RemovalPolicy.DESTROY
        )

        # Log group for video ingestion Lambda
        self.video_ingestion_log_group = logs.LogGroup(
            self,
            "VideoIngestionLogGroup",
            log_group_name=f"/aws/lambda/video-ingestion-{self.environment_name}",
            retention=logs.RetentionDays.ONE_MONTH,
            removal_policy=RemovalPolicy.RETAIN if self.environment_name == "prod" else RemovalPolicy.DESTROY
        )

        # Log group for metadata extraction Lambda
        self.metadata_extraction_log_group = logs.LogGroup(
            self,
            "MetadataExtractionLogGroup",
            log_group_name=f"/aws/lambda/metadata-extraction-{self.environment_name}",
            retention=logs.RetentionDays.ONE_MONTH,
            removal_policy=RemovalPolicy.RETAIN if self.environment_name == "prod" else RemovalPolicy.DESTROY
        )

        # Log group for API Gateway
        self.api_gateway_log_group = logs.LogGroup(
            self,
            "ApiGatewayLogGroup",
            log_group_name=f"/aws/apigateway/video-archiving-api-{self.environment_name}",
            retention=logs.RetentionDays.ONE_MONTH,
            removal_policy=RemovalPolicy.RETAIN if self.environment_name == "prod" else RemovalPolicy.DESTROY
        )

        # Create metric filters for error patterns
        self._create_metric_filters()

    def _create_metric_filters(self):
        """Create metric filters for log analysis"""

        # Error metric filter for stream detection
        logs.MetricFilter(
            self,
            "StreamDetectionErrorFilter",
            log_group=self.stream_detection_log_group,
            filter_pattern="[timestamp, request_id, level, message]",
            metric_namespace="VideoArchiving",
            metric_name="StreamDetectionErrors",
            metric_value=1,
            default_value=0
        )

        # Error metric filter for video ingestion
        logs.MetricFilter(
            self,
            "VideoIngestionErrorFilter",
            log_group=self.video_ingestion_log_group,
            filter_pattern="[timestamp, request_id, level, message]",
            metric_namespace="VideoArchiving",
            metric_name="VideoIngestionErrors",
            metric_value=1,
            default_value=0
        )

        # Error metric filter for metadata extraction
        logs.MetricFilter(
            self,
            "MetadataExtractionErrorFilter",
            log_group=self.metadata_extraction_log_group,
            filter_pattern="[timestamp, request_id, level, message]",
            metric_namespace="VideoArchiving",
            metric_name="MetadataExtractionErrors",
            metric_value=1,
            default_value=0
        )

    def _create_cloudwatch_alarms(self):
        """Create CloudWatch alarms for monitoring"""

        # Lambda function alarms
        if self.stream_detection_lambda:
            self._create_lambda_alarms(self.stream_detection_lambda, "StreamDetection")
        
        if self.video_ingestion_lambda:
            self._create_lambda_alarms(self.video_ingestion_lambda, "VideoIngestion")
        
        if self.metadata_extraction_lambda:
            self._create_lambda_alarms(self.metadata_extraction_lambda, "MetadataExtraction")

        # S3 storage alarms
        if self.video_bucket:
            self._create_s3_alarms()

        # DynamoDB alarms
        if self.metadata_table:
            self._create_dynamodb_alarms()

        # Custom application alarms
        self._create_application_alarms()

    def _create_lambda_alarms(self, lambda_function: _lambda.Function, function_name: str):
        """Create alarms for a specific Lambda function"""

        # Error rate alarm
        cloudwatch.Alarm(
            self,
            f"{function_name}ErrorAlarm",
            alarm_name=f"VideoArchiving-{function_name}-Errors-{self.environment_name}",
            alarm_description=f"High error rate for {function_name} Lambda",
            metric=cloudwatch.Metric(
                namespace="AWS/Lambda",
                metric_name="Errors",
                dimensions_map={
                    "FunctionName": lambda_function.function_name
                },
                statistic="Sum",
                period=Duration.minutes(5)
            ),
            threshold=5,
            evaluation_periods=2,
            treat_missing_data=cloudwatch.TreatMissingData.NOT_BREACHING,
            alarm_actions=[self.alarm_topic] if self.alarm_topic else None
        )

        # Duration alarm
        cloudwatch.Alarm(
            self,
            f"{function_name}DurationAlarm",
            alarm_name=f"VideoArchiving-{function_name}-Duration-{self.environment_name}",
            alarm_description=f"High duration for {function_name} Lambda",
            metric=cloudwatch.Metric(
                namespace="AWS/Lambda",
                metric_name="Duration",
                dimensions_map={
                    "FunctionName": lambda_function.function_name
                },
                statistic="Average",
                period=Duration.minutes(5)
            ),
            threshold=300000,  # 5 minutes in milliseconds
            evaluation_periods=2,
            treat_missing_data=cloudwatch.TreatMissingData.NOT_BREACHING,
            alarm_actions=[self.alarm_topic] if self.alarm_topic else None
        )

        # Throttles alarm
        cloudwatch.Alarm(
            self,
            f"{function_name}ThrottleAlarm",
            alarm_name=f"VideoArchiving-{function_name}-Throttles-{self.environment_name}",
            alarm_description=f"High throttling for {function_name} Lambda",
            metric=cloudwatch.Metric(
                namespace="AWS/Lambda",
                metric_name="Throttles",
                dimensions_map={
                    "FunctionName": lambda_function.function_name
                },
                statistic="Sum",
                period=Duration.minutes(5)
            ),
            threshold=10,
            evaluation_periods=2,
            treat_missing_data=cloudwatch.TreatMissingData.NOT_BREACHING,
            alarm_actions=[self.alarm_topic] if self.alarm_topic else None
        )

    def _create_s3_alarms(self):
        """Create alarms for S3 storage"""

        # S3 4XX errors
        cloudwatch.Alarm(
            self,
            "S34XXErrorAlarm",
            alarm_name=f"VideoArchiving-S34XXErrors-{self.environment_name}",
            alarm_description="High 4XX error rate for S3 bucket",
            metric=cloudwatch.Metric(
                namespace="AWS/S3",
                metric_name="4XXErrors",
                dimensions_map={
                    "BucketName": self.video_bucket.bucket_name
                },
                statistic="Sum",
                period=Duration.minutes(5)
            ),
            threshold=50,
            evaluation_periods=2,
            treat_missing_data=cloudwatch.TreatMissingData.NOT_BREACHING,
            alarm_actions=[self.alarm_topic] if self.alarm_topic else None
        )

        # S3 5XX errors
        cloudwatch.Alarm(
            self,
            "S35XXErrorAlarm",
            alarm_name=f"VideoArchiving-S35XXErrors-{self.environment_name}",
            alarm_description="High 5XX error rate for S3 bucket",
            metric=cloudwatch.Metric(
                namespace="AWS/S3",
                metric_name="5XXErrors",
                dimensions_map={
                    "BucketName": self.video_bucket.bucket_name
                },
                statistic="Sum",
                period=Duration.minutes(5)
            ),
            threshold=10,
            evaluation_periods=2,
            treat_missing_data=cloudwatch.TreatMissingData.NOT_BREACHING,
            alarm_actions=[self.alarm_topic] if self.alarm_topic else None
        )

    def _create_dynamodb_alarms(self):
        """Create alarms for DynamoDB tables"""

        # Read throttling
        cloudwatch.Alarm(
            self,
            "DynamoDBReadThrottleAlarm",
            alarm_name=f"VideoArchiving-DynamoDBReadThrottle-{self.environment_name}",
            alarm_description="High read throttling for DynamoDB table",
            metric=cloudwatch.Metric(
                namespace="AWS/DynamoDB",
                metric_name="ReadThrottleEvents",
                dimensions_map={
                    "TableName": self.metadata_table.table_name
                },
                statistic="Sum",
                period=Duration.minutes(5)
            ),
            threshold=100,
            evaluation_periods=2,
            treat_missing_data=cloudwatch.TreatMissingData.NOT_BREACHING,
            alarm_actions=[self.alarm_topic] if self.alarm_topic else None
        )

        # Write throttling
        cloudwatch.Alarm(
            self,
            "DynamoDBWriteThrottleAlarm",
            alarm_name=f"VideoArchiving-DynamoDBWriteThrottle-{self.environment_name}",
            alarm_description="High write throttling for DynamoDB table",
            metric=cloudwatch.Metric(
                namespace="AWS/DynamoDB",
                metric_name="WriteThrottleEvents",
                dimensions_map={
                    "TableName": self.metadata_table.table_name
                },
                statistic="Sum",
                period=Duration.minutes(5)
            ),
            threshold=100,
            evaluation_periods=2,
            treat_missing_data=cloudwatch.TreatMissingData.NOT_BREACHING,
            alarm_actions=[self.alarm_topic] if self.alarm_topic else None
        )

    def _create_application_alarms(self):
        """Create application-specific alarms"""

        # Custom error metric alarm
        cloudwatch.Alarm(
            self,
            "ApplicationErrorAlarm",
            alarm_name=f"VideoArchiving-ApplicationErrors-{self.environment_name}",
            alarm_description="High application error rate",
            metric=cloudwatch.Metric(
                namespace="VideoArchiving",
                metric_name="ApplicationErrors",
                statistic="Sum",
                period=Duration.minutes(5)
            ),
            threshold=20,
            evaluation_periods=2,
            treat_missing_data=cloudwatch.TreatMissingData.NOT_BREACHING,
            alarm_actions=[self.alarm_topic] if self.alarm_topic else None
        )

        # No streams detected alarm
        cloudwatch.Alarm(
            self,
            "NoStreamsDetectedAlarm",
            alarm_name=f"VideoArchiving-NoStreamsDetected-{self.environment_name}",
            alarm_description="No streams detected for extended period",
            metric=cloudwatch.Metric(
                namespace="VideoArchiving",
                metric_name="StreamsDetected",
                statistic="Sum",
                period=Duration.hours(1)
            ),
            threshold=1,
            evaluation_periods=24,  # 24 hours with no streams
            treat_missing_data=cloudwatch.TreatMissingData.BREACHING,
            alarm_actions=[self.alarm_topic] if self.alarm_topic else None
        )

    def _create_dashboards(self):
        """Create CloudWatch dashboards"""

        # Main dashboard
        self.main_dashboard = cloudwatch.Dashboard(
            self,
            "MainDashboard",
            dashboard_name=f"video-archiving-main-{self.environment_name}",
            dashboard_title=f"Video Archiving System - {self.environment_name.title()}",
            period_override=cloudwatch.PeriodOverride.AUTO
        )

        # Add widgets to dashboard
        self._add_dashboard_widgets()

    def _add_dashboard_widgets(self):
        """Add widgets to the main dashboard"""

        # Lambda function metrics
        lambda_widgets = []
        
        if self.stream_detection_lambda:
            lambda_widgets.append(
                cloudwatch.GraphWidget(
                    title="Stream Detection Lambda",
                    left=[cloudwatch.Metric(
                        namespace="AWS/Lambda",
                        metric_name="Invocations",
                        dimensions_map={"FunctionName": self.stream_detection_lambda.function_name},
                        statistic="Sum",
                        period=Duration.minutes(5)
                    )],
                    right=[cloudwatch.Metric(
                        namespace="AWS/Lambda",
                        metric_name="Errors",
                        dimensions_map={"FunctionName": self.stream_detection_lambda.function_name},
                        statistic="Sum",
                        period=Duration.minutes(5)
                    )],
                    width=6,
                    height=6
                )
            )

        if self.video_ingestion_lambda:
            lambda_widgets.append(
                cloudwatch.GraphWidget(
                    title="Video Ingestion Lambda",
                    left=[cloudwatch.Metric(
                        namespace="AWS/Lambda",
                        metric_name="Invocations",
                        dimensions_map={"FunctionName": self.video_ingestion_lambda.function_name},
                        statistic="Sum",
                        period=Duration.minutes(5)
                    )],
                    right=[cloudwatch.Metric(
                        namespace="AWS/Lambda",
                        metric_name="Errors",
                        dimensions_map={"FunctionName": self.video_ingestion_lambda.function_name},
                        statistic="Sum",
                        period=Duration.minutes(5)
                    )],
                    width=6,
                    height=6
                )
            )

        # S3 metrics
        s3_widgets = []
        if self.video_bucket:
            s3_widgets.append(
                cloudwatch.GraphWidget(
                    title="S3 Storage Metrics",
                    left=[cloudwatch.Metric(
                        namespace="AWS/S3",
                        metric_name="BucketSizeBytes",
                        dimensions_map={
                            "BucketName": self.video_bucket.bucket_name,
                            "StorageType": "StandardStorage"
                        },
                        statistic="Average",
                        period=Duration.hours(1)
                    )],
                    right=[cloudwatch.Metric(
                        namespace="AWS/S3",
                        metric_name="AllRequests",
                        dimensions_map={"BucketName": self.video_bucket.bucket_name},
                        statistic="Sum",
                        period=Duration.minutes(5)
                    )],
                    width=12,
                    height=6
                )
            )

        # Add all widgets to dashboard
        all_widgets = lambda_widgets + s3_widgets
        
        if all_widgets:
            self.main_dashboard.add_widgets(*all_widgets)

    def _create_custom_metrics(self):
        """Create custom CloudWatch metrics"""

        # Custom metric for stream count
        self.stream_count_metric = cloudwatch.Metric(
            namespace="VideoArchiving",
            metric_name="ActiveStreams",
            statistic="Sum",
            period=Duration.minutes(1)
        )

        # Custom metric for recording count
        self.recording_count_metric = cloudwatch.Metric(
            namespace="VideoArchiving",
            metric_name="ActiveRecordings",
            statistic="Sum",
            period=Duration.minutes(1)
        )

        # Custom metric for processing queue depth
        self.queue_depth_metric = cloudwatch.Metric(
            namespace="VideoArchiving",
            metric_name="ProcessingQueueDepth",
            statistic="Average",
            period=Duration.minutes(1)
        )

    def _create_monitoring_outputs(self):
        """Create CloudFormation outputs for monitoring resources"""

        CfnOutput(
            self,
            "AlarmTopicArn",
            value=self.alarm_topic.topic_arn,
            description="ARN of the SNS topic for alarm notifications",
            export_name=f"{self.environment_name}-AlarmTopicArn"
        )

        CfnOutput(
            self,
            "MainDashboardUrl",
            value=f"https://{self.region}.console.aws.amazon.com/cloudwatch/home?region={self.region}#dashboards:name=video-archiving-main-{self.environment_name}",
            description="URL of the main CloudWatch dashboard",
            export_name=f"{self.environment_name}-MainDashboardUrl"
        )

        if self.stream_detection_log_group:
            CfnOutput(
                self,
                "StreamDetectionLogGroup",
                value=self.stream_detection_log_group.log_group_name,
                description="Name of the stream detection log group",
                export_name=f"{self.environment_name}-StreamDetectionLogGroup"
            )

        if self.video_ingestion_log_group:
            CfnOutput(
                self,
                "VideoIngestionLogGroup",
                value=self.video_ingestion_log_group.log_group_name,
                description="Name of the video ingestion log group",
                export_name=f"{self.environment_name}-VideoIngestionLogGroup"
            )