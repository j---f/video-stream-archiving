from aws_cdk import (
    Stack,
    RemovalPolicy,
    aws_lambda as _lambda,
    aws_apigateway as apigateway,
    aws_sqs as sqs,
    aws_iam as iam,
    aws_s3 as s3,
    aws_dynamodb as dynamodb,
    CfnOutput,
    Duration,
    Size
)
from constructs import Construct


class ComputeStack(Stack):
    """
    Compute stack providing Lambda functions for video processing.
    Includes functions for stream detection, ingestion, metadata extraction, and error handling.
    """

    def __init__(self, scope: Construct, construct_id: str, 
                 environment_name: str = "dev",
                 video_bucket=None,
                 metadata_table=None,
                 recordings_table=None,
                 config_table=None,
                 ingestion_role=None,
                 processing_role=None,
                 **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        self.environment_name = environment_name
        self.video_bucket = video_bucket
        self.metadata_table = metadata_table
        self.recordings_table = recordings_table
        self.config_table = config_table
        self.ingestion_role = ingestion_role
        self.processing_role = processing_role
        
        # Create compute resources
        self._create_lambda_functions()
        self._create_api_gateway()
        self._create_queues()

    def _create_lambda_functions(self):
        """Create Lambda functions for video processing"""

        # Stream Detection Lambda
        self.stream_detection_lambda = _lambda.Function(
            self,
            "StreamDetectionLambda",
            function_name=f"video-stream-detection-{self.environment_name}",
            runtime=_lambda.Runtime.PYTHON_3_9,
            handler="stream_detection.lambda_handler",
            role=self.ingestion_role,
            code=_lambda.Code.from_asset("../lambda/stream_detection"),
            timeout=Duration.minutes(15),
            memory_size=512,
            environment={
                "ENVIRONMENT": self.environment_name,
                "CONFIG_TABLE_NAME": self.config_table.table_name if self.config_table else "",
                "METADATA_TABLE_NAME": self.metadata_table.table_name if self.metadata_table else "",
                "EVENT_BUS_NAME": f"video-archiving-events-{self.environment_name}"
            },
            dead_letter_queue_enabled=True,
            retry_attempts=3,
            tracing=_lambda.Tracing.ACTIVE,
            layers=[self._create_common_layer()]
        )

        # Video Ingestion Lambda
        self.video_ingestion_lambda = _lambda.Function(
            self,
            "VideoIngestionLambda",
            function_name=f"video-ingestion-{self.environment_name}",
            runtime=_lambda.Runtime.PYTHON_3_9,
            handler="video_ingestion.lambda_handler",
            role=self.ingestion_role,
            code=_lambda.Code.from_asset("../lambda/video_ingestion"),
            timeout=Duration.minutes(15),
            memory_size=1024,
            ephemeral_storage_size=Size.gibibytes(10),
            environment={
                "ENVIRONMENT": self.environment_name,
                "VIDEO_BUCKET_NAME": self.video_bucket.bucket_name if self.video_bucket else "",
                "METADATA_TABLE_NAME": self.metadata_table.table_name if self.metadata_table else "",
                "RECORDINGS_TABLE_NAME": self.recordings_table.table_name if self.recordings_table else "",
                "ACTIVE_RECORDINGS_TABLE_NAME": f"active-recordings-{self.environment_name}",
                "EVENT_BUS_NAME": f"video-archiving-events-{self.environment_name}",
                "FFMPEG_PATH": "/opt/bin/ffmpeg"
            },
            dead_letter_queue_enabled=True,
            retry_attempts=2,
            tracing=_lambda.Tracing.ACTIVE,
            layers=[self._create_common_layer(), self._create_ffmpeg_layer()]
        )

        # Metadata Extraction Lambda
        self.metadata_extraction_lambda = _lambda.Function(
            self,
            "MetadataExtractionLambda",
            function_name=f"metadata-extraction-{self.environment_name}",
            runtime=_lambda.Runtime.PYTHON_3_9,
            handler="metadata_extraction.lambda_handler",
            role=self.processing_role,
            code=_lambda.Code.from_asset("../lambda/metadata_extraction"),
            timeout=Duration.minutes(10),
            memory_size=1024,
            ephemeral_storage_size=Size.gibibytes(2),
            environment={
                "ENVIRONMENT": self.environment_name,
                "VIDEO_BUCKET_NAME": self.video_bucket.bucket_name if self.video_bucket else "",
                "METADATA_TABLE_NAME": self.metadata_table.table_name if self.metadata_table else "",
                "RECORDINGS_TABLE_NAME": self.recordings_table.table_name if self.recordings_table else "",
                "THUMBNAILS_BUCKET_NAME": f"video-thumbnails-{self.account}-{self.environment_name}",
                "EVENT_BUS_NAME": f"video-archiving-events-{self.environment_name}"
            },
            dead_letter_queue_enabled=True,
            retry_attempts=3,
            tracing=_lambda.Tracing.ACTIVE,
            layers=[self._create_common_layer(), self._create_media_processing_layer()]
        )

        # Video Transcoding Lambda
        self.video_transcoding_lambda = _lambda.Function(
            self,
            "VideoTranscodingLambda",
            function_name=f"video-transcoding-{self.environment_name}",
            runtime=_lambda.Runtime.PYTHON_3_9,
            handler="video_transcoding.lambda_handler",
            role=self.processing_role,
            code=_lambda.Code.from_asset("../lambda/video_transcoding"),
            timeout=Duration.minutes(30),
            memory_size=2048,
            ephemeral_storage_size=Size.gibibytes(10),
            environment={
                "ENVIRONMENT": self.environment_name,
                "VIDEO_BUCKET_NAME": self.video_bucket.bucket_name if self.video_bucket else "",
                "METADATA_TABLE_NAME": self.metadata_table.table_name if self.metadata_table else "",
                "RECORDINGS_TABLE_NAME": self.recordings_table.table_name if self.recordings_table else "",
                "EVENT_BUS_NAME": f"video-archiving-events-{self.environment_name}",
                "FFMPEG_PATH": "/opt/bin/ffmpeg"
            },
            dead_letter_queue_enabled=True,
            retry_attempts=2,
            tracing=_lambda.Tracing.ACTIVE,
            layers=[self._create_common_layer(), self._create_ffmpeg_layer()]
        )

        # Storage Tiering Lambda
        self.storage_tiering_lambda = _lambda.Function(
            self,
            "StorageTieringLambda",
            function_name=f"storage-tiering-{self.environment_name}",
            runtime=_lambda.Runtime.PYTHON_3_9,
            handler="storage_tiering.lambda_handler",
            role=self.processing_role,
            code=_lambda.Code.from_asset("../lambda/storage_tiering"),
            timeout=Duration.minutes(15),
            memory_size=512,
            environment={
                "ENVIRONMENT": self.environment_name,
                "VIDEO_BUCKET_NAME": self.video_bucket.bucket_name if self.video_bucket else "",
                "RECORDINGS_TABLE_NAME": self.recordings_table.table_name if self.recordings_table else "",
                "EVENT_BUS_NAME": f"video-archiving-events-{self.environment_name}"
            },
            dead_letter_queue_enabled=True,
            retry_attempts=3,
            tracing=_lambda.Tracing.ACTIVE,
            layers=[self._create_common_layer()]
        )

        # Error Handling Lambda
        self.error_handling_lambda = _lambda.Function(
            self,
            "ErrorHandlingLambda",
            function_name=f"error-handling-{self.environment_name}",
            runtime=_lambda.Runtime.PYTHON_3_9,
            handler="error_handling.lambda_handler",
            role=self.processing_role,
            code=_lambda.Code.from_asset("../lambda/error_handling"),
            timeout=Duration.minutes(5),
            memory_size=256,
            environment={
                "ENVIRONMENT": self.environment_name,
                "ERROR_LOG_TABLE_NAME": f"error-log-{self.environment_name}",
                "ALERT_TOPIC_ARN": f"arn:aws:sns:{self.region}:{self.account}:video-archiving-alerts-{self.environment_name}"
            },
            dead_letter_queue_enabled=True,
            retry_attempts=1,
            tracing=_lambda.Tracing.ACTIVE,
            layers=[self._create_common_layer()]
        )

        # Webhook Processing Lambda
        self.webhook_processing_lambda = _lambda.Function(
            self,
            "WebhookProcessingLambda",
            function_name=f"webhook-processing-{self.environment_name}",
            runtime=_lambda.Runtime.PYTHON_3_9,
            handler="webhook_processing.lambda_handler",
            role=self.ingestion_role,
            code=_lambda.Code.from_asset("../lambda/webhook_processing"),
            timeout=Duration.minutes(1),
            memory_size=256,
            environment={
                "ENVIRONMENT": self.environment_name,
                "METADATA_TABLE_NAME": self.metadata_table.table_name if self.metadata_table else "",
                "EVENT_BUS_NAME": f"video-archiving-events-{self.environment_name}"
            },
            dead_letter_queue_enabled=True,
            retry_attempts=3,
            tracing=_lambda.Tracing.ACTIVE,
            layers=[self._create_common_layer()]
        )

    def _create_api_gateway(self):
        """Create API Gateway for video stream ingestion"""

        # Create API Gateway
        self.api_gateway = apigateway.RestApi(
            self,
            "VideoArchivingApi",
            rest_api_name=f"video-archiving-api-{self.environment_name}",
            description="API Gateway for video stream archiving system",
            deploy_options=apigateway.StageOptions(
                stage_name=self.environment_name,
                logging_level=apigateway.MethodLoggingLevel.INFO,
                data_trace_enabled=True,
                throttling_rate_limit=100,
                throttling_burst_limit=200
            ),
            endpoint_configuration=apigateway.EndpointConfiguration(
                types=[apigateway.EndpointType.REGIONAL]
            ),
            default_cors_preflight_options=apigateway.CorsOptions(
                allow_origins=apigateway.Cors.ALL_ORIGINS,
                allow_methods=apigateway.Cors.ALL_METHODS,
                allow_headers=apigateway.Cors.DEFAULT_HEADERS
            )
        )

        # Create resources and methods
        ingest_resource = self.api_gateway.root.add_resource("ingest")
        
        # POST method for stream ingestion
        ingest_resource.add_method(
            "POST",
            apigateway.LambdaIntegration(self.video_ingestion_lambda),
            method_responses=[
                apigateway.MethodResponse(
                    status_code="200",
                    response_parameters={
                        "method.response.header.Content-Type": True
                    }
                ),
                apigateway.MethodResponse(status_code="400"),
                apigateway.MethodResponse(status_code="500")
            ],
            request_parameters={
                "method.request.header.Content-Type": True
            }
        )

        # Webhook resource
        webhook_resource = self.api_gateway.root.add_resource("webhook")
        webhook_platform_resource = webhook_resource.add_resource("{platform}")
        
        webhook_platform_resource.add_method(
            "POST",
            apigateway.LambdaIntegration(self.webhook_processing_lambda),
            method_responses=[
                apigateway.MethodResponse(status_code="200"),
                apigateway.MethodResponse(status_code="400"),
                apigateway.MethodResponse(status_code="500")
            ]
        )

        # Status resource
        status_resource = self.api_gateway.root.add_resource("status")
        status_resource.add_method(
            "GET",
            apigateway.LambdaIntegration(self.stream_detection_lambda),
            method_responses=[
                apigateway.MethodResponse(status_code="200")
            ]
        )

    def _create_queues(self):
        """Create SQS queues for processing"""

        # Main processing queue
        self.processing_queue = sqs.Queue(
            self,
            "VideoProcessingQueue",
            queue_name=f"video-processing-queue-{self.environment_name}",
            visibility_timeout=Duration.minutes(15),
            message_retention_period=Duration.days(14),
            dead_letter_queue=self.dead_letter_queue,
            max_receive_count=3,
            encryption=sqs.QueueEncryption.KMS_MANAGED,
            removal_policy=RemovalPolicy.RETAIN if self.environment_name == "prod" else RemovalPolicy.DESTROY
        )

        # Dead letter queue
        self.dead_letter_queue = sqs.Queue(
            self,
            "VideoDeadLetterQueue",
            queue_name=f"video-dead-letter-queue-{self.environment_name}",
            visibility_timeout=Duration.minutes(15),
            message_retention_period=Duration.days(14),
            encryption=sqs.QueueEncryption.KMS_MANAGED,
            removal_policy=RemovalPolicy.RETAIN if self.environment_name == "prod" else RemovalPolicy.DESTROY
        )

        # High priority queue for urgent processing
        self.priority_queue = sqs.Queue(
            self,
            "VideoPriorityQueue",
            queue_name=f"video-priority-queue-{self.environment_name}",
            visibility_timeout=Duration.minutes(10),
            message_retention_period=Duration.days(7),
            dead_letter_queue=self.dead_letter_queue,
            max_receive_count=2,
            encryption=sqs.QueueEncryption.KMS_MANAGED,
            removal_policy=RemovalPolicy.RETAIN if self.environment_name == "prod" else RemovalPolicy.DESTROY,
            priority=10  # Higher priority than main queue
        )

        # Grant queue permissions to Lambda functions
        self.processing_queue.grant_send_messages(self.video_ingestion_lambda)
        self.processing_queue.grant_consume_messages(self.metadata_extraction_lambda)
        self.processing_queue.grant_consume_messages(self.video_transcoding_lambda)
        
        self.priority_queue.grant_send_messages(self.video_ingestion_lambda)
        self.priority_queue.grant_consume_messages(self.metadata_extraction_lambda)
        
        self.dead_letter_queue.grant_send_messages(self.error_handling_lambda)
        self.dead_letter_queue.grant_consume_messages(self.error_handling_lambda)

    def _create_common_layer(self):
        """Create common Lambda layer with shared dependencies"""
        
        return _lambda.LayerVersion(
            self,
            "CommonLayer",
            layer_name=f"video-archiving-common-{self.environment_name}",
            code=_lambda.Code.from_asset("../layers/common"),
            compatible_runtimes=[_lambda.Runtime.PYTHON_3_9],
            description="Common dependencies for video archiving Lambda functions",
            removal_policy=RemovalPolicy.RETAIN if self.environment_name == "prod" else RemovalPolicy.DESTROY
        )

    def _create_ffmpeg_layer(self):
        """Create Lambda layer with FFmpeg binary"""
        
        return _lambda.LayerVersion(
            self,
            "FFmpegLayer",
            layer_name=f"ffmpeg-{self.environment_name}",
            code=_lambda.Code.from_asset("../layers/ffmpeg"),
            compatible_runtimes=[_lambda.Runtime.PYTHON_3_9],
            description="FFmpeg binary for video processing",
            removal_policy=RemovalPolicy.RETAIN if self.environment_name == "prod" else RemovalPolicy.DESTROY
        )

    def _create_media_processing_layer(self):
        """Create Lambda layer with media processing libraries"""
        
        return _lambda.LayerVersion(
            self,
            "MediaProcessingLayer",
            layer_name=f"media-processing-{self.environment_name}",
            code=_lambda.Code.from_asset("../layers/media_processing"),
            compatible_runtimes=[_lambda.Runtime.PYTHON_3_9],
            description="Media processing libraries for metadata extraction",
            removal_policy=RemovalPolicy.RETAIN if self.environment_name == "prod" else RemovalPolicy.DESTROY
        )

    def _create_function_outputs(self):
        """Create CloudFormation outputs for Lambda functions"""

        functions = [
            ("StreamDetectionLambdaArn", self.stream_detection_lambda.function_arn, "Stream detection Lambda"),
            ("VideoIngestionLambdaArn", self.video_ingestion_lambda.function_arn, "Video ingestion Lambda"),
            ("MetadataExtractionLambdaArn", self.metadata_extraction_lambda.function_arn, "Metadata extraction Lambda"),
            ("VideoTranscodingLambdaArn", self.video_transcoding_lambda.function_arn, "Video transcoding Lambda"),
            ("StorageTieringLambdaArn", self.storage_tiering_lambda.function_arn, "Storage tiering Lambda"),
            ("ErrorHandlingLambdaArn", self.error_handling_lambda.function_arn, "Error handling Lambda"),
            ("WebhookProcessingLambdaArn", self.webhook_processing_lambda.function_arn, "Webhook processing Lambda")
        ]

        for output_id, function_arn, description in functions:
            CfnOutput(
                self,
                output_id,
                value=function_arn,
                description=description,
                export_name=f"{self.environment_name}-{output_id}"
            )

        # API Gateway output
        CfnOutput(
            self,
            "ApiGatewayUrl",
            value=self.api_gateway.url,
            description="URL of the API Gateway",
            export_name=f"{self.environment_name}-ApiGatewayUrl"
        )

        # Queue outputs
        CfnOutput(
            self,
            "ProcessingQueueUrl",
            value=self.processing_queue.queue_url,
            description="URL of the main processing queue",
            export_name=f"{self.environment_name}-ProcessingQueueUrl"
        )

        CfnOutput(
            self,
            "DeadLetterQueueUrl",
            value=self.dead_letter_queue.queue_url,
            description="URL of the dead letter queue",
            export_name=f"{self.environment_name}-DeadLetterQueueUrl"
        )