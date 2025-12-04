from aws_cdk import (
    Stack,
    RemovalPolicy,
    aws_iam as iam,
    aws_kms as kms,
    CfnOutput
)
from constructs import Construct


class SecurityStack(Stack):
    """
    Security stack providing KMS keys and IAM roles for the video archiving system.
    This stack should be deployed first as other stacks depend on its resources.
    """

    def __init__(self, scope: Construct, construct_id: str, 
                 environment_name: str = "dev", **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        self.environment_name = environment_name
        
        # Create KMS keys for different purposes
        self._create_kms_keys()
        
        # Create IAM roles for different Lambda functions
        self._create_iam_roles()

    def _create_kms_keys(self):
        """Create KMS keys for different encryption purposes"""

        # KMS key for video encryption
        self.video_encryption_key = kms.Key(
            self,
            "VideoEncryptionKey",
            description=f"KMS key for video encryption - {self.environment_name}",
            enable_key_rotation=True,
            removal_policy=RemovalPolicy.RETAIN if self.environment_name == "prod" else RemovalPolicy.DESTROY,
            alias=f"alias/video-archiving-{self.environment_name}-videos"
        )

        # KMS key for database encryption
        self.database_encryption_key = kms.Key(
            self,
            "DatabaseEncryptionKey",
            description=f"KMS key for database encryption - {self.environment_name}",
            enable_key_rotation=True,
            removal_policy=RemovalPolicy.RETAIN if self.environment_name == "prod" else RemovalPolicy.DESTROY,
            alias=f"alias/video-archiving-{self.environment_name}-database"
        )

        # KMS key for configuration encryption
        self.config_encryption_key = kms.Key(
            self,
            "ConfigEncryptionKey",
            description=f"KMS key for configuration encryption - {self.environment_name}",
            enable_key_rotation=True,
            removal_policy=RemovalPolicy.RETAIN if self.environment_name == "prod" else RemovalPolicy.DESTROY,
            alias=f"alias/video-archiving-{self.environment_name}-config"
        )

        # KMS key for logs encryption
        self.logs_encryption_key = kms.Key(
            self,
            "LogsEncryptionKey",
            description=f"KMS key for logs encryption - {self.environment_name}",
            enable_key_rotation=True,
            removal_policy=RemovalPolicy.RETAIN if self.environment_name == "prod" else RemovalPolicy.DESTROY,
            alias=f"alias/video-archiving-{self.environment_name}-logs"
        )

    def _create_iam_roles(self):
        """Create IAM roles for different Lambda functions with least privilege"""

        # Role for stream detection Lambda
        self.stream_detection_role = iam.Role(
            self,
            "StreamDetectionRole",
            assumed_by=iam.ServicePrincipal("lambda.amazonaws.com"),
            description="IAM role for stream detection Lambda function",
            inline_policies={
                "StreamDetectionPolicy": iam.PolicyDocument(
                    statements=[
                        iam.PolicyStatement(
                            effect=iam.Effect.ALLOW,
                            actions=[
                                "logs:CreateLogGroup",
                                "logs:CreateLogStream",
                                "logs:PutLogEvents"
                            ],
                            resources=["arn:aws:logs:*:*:*"]
                        ),
                        iam.PolicyStatement(
                            effect=iam.Effect.ALLOW,
                            actions=[
                                "dynamodb:GetItem",
                                "dynamodb:Query",
                                "dynamodb:Scan",
                                "dynamodb:UpdateItem",
                                "dynamodb:PutItem"
                            ],
                            resources=[
                                f"arn:aws:dynamodb:{self.region}:{self.account}:table/channel-monitoring-config-{self.environment_name}",
                                f"arn:aws:dynamodb:{self.region}:{self.account}:table/channel-monitoring-config-{self.environment_name}/index/*"
                            ]
                        ),
                        iam.PolicyStatement(
                            effect=iam.Effect.ALLOW,
                            actions=[
                                "events:PutEvents"
                            ],
                            resources=["*"]
                        ),
                        iam.PolicyStatement(
                            effect=iam.Effect.ALLOW,
                            actions=[
                                "ssm:GetParameter",
                                "ssm:GetParameters"
                            ],
                            resources=[
                                f"arn:aws:ssm:{self.region}:{self.account}:parameter/video-archiving-{self.environment_name}/*"
                            ]
                        ),
                        iam.PolicyStatement(
                            effect=iam.Effect.ALLOW,
                            actions=[
                                "secretsmanager:GetSecretValue"
                            ],
                            resources=[
                                f"arn:aws:secretsmanager:{self.region}:{self.account}:secret:video-archiving-{self.environment_name}-*"
                            ]
                        )
                    ]
                )
            }
        )

        # Role for video ingestion Lambda
        self.ingestion_role = iam.Role(
            self,
            "IngestionRole",
            assumed_by=iam.ServicePrincipal("lambda.amazonaws.com"),
            description="IAM role for video ingestion Lambda function",
            inline_policies={
                "IngestionPolicy": iam.PolicyDocument(
                    statements=[
                        iam.PolicyStatement(
                            effect=iam.Effect.ALLOW,
                            actions=[
                                "logs:CreateLogGroup",
                                "logs:CreateLogStream",
                                "logs:PutLogEvents"
                            ],
                            resources=["arn:aws:logs:*:*:*"]
                        ),
                        iam.PolicyStatement(
                            effect=iam.Effect.ALLOW,
                            actions=[
                                "s3:PutObject",
                                "s3:PutObjectAcl",
                                "s3:GetObject",
                                "s3:DeleteObject"
                            ],
                            resources=[
                                f"arn:aws:s3:::video-stream-archive-{self.account}/*"
                            ]
                        ),
                        iam.PolicyStatement(
                            effect=iam.Effect.ALLOW,
                            actions=[
                                "kms:Encrypt",
                                "kms:Decrypt",
                                "kms:GenerateDataKey"
                            ],
                            resources=[self.video_encryption_key.key_arn]
                        ),
                        iam.PolicyStatement(
                            effect=iam.Effect.ALLOW,
                            actions=[
                                "dynamodb:GetItem",
                                "dynamodb:UpdateItem",
                                "dynamodb:PutItem",
                                "dynamodb:DeleteItem"
                            ],
                            resources=[
                                f"arn:aws:dynamodb:{self.region}:{self.account}:table/active-recordings-{self.environment_name}",
                                f"arn:aws:dynamodb:{self.region}:{self.account}:table/recording-sessions-{self.environment_name}",
                                f"arn:aws:dynamodb:{self.region}:{self.account}:table/stream-metadata-{self.environment_name}"
                            ]
                        ),
                        iam.PolicyStatement(
                            effect=iam.Effect.ALLOW,
                            actions=[
                                "events:PutEvents"
                            ],
                            resources=["*"]
                        ),
                        iam.PolicyStatement(
                            effect=iam.Effect.ALLOW,
                            actions=[
                                "xray:PutTraceSegments",
                                "xray:PutTelemetryRecords"
                            ],
                            resources=["*"]
                        )
                    ]
                )
            }
        )

        # Role for processing Lambda (metadata extraction, transcoding, etc.)
        self.processing_role = iam.Role(
            self,
            "ProcessingRole",
            assumed_by=iam.ServicePrincipal("lambda.amazonaws.com"),
            description="IAM role for video processing Lambda functions",
            inline_policies={
                "ProcessingPolicy": iam.PolicyDocument(
                    statements=[
                        iam.PolicyStatement(
                            effect=iam.Effect.ALLOW,
                            actions=[
                                "logs:CreateLogGroup",
                                "logs:CreateLogStream",
                                "logs:PutLogEvents"
                            ],
                            resources=["arn:aws:logs:*:*:*"]
                        ),
                        iam.PolicyStatement(
                            effect=iam.Effect.ALLOW,
                            actions=[
                                "s3:GetObject",
                                "s3:PutObject",
                                "s3:CopyObject",
                                "s3:DeleteObject"
                            ],
                            resources=[
                                f"arn:aws:s3:::video-stream-archive-{self.account}/*"
                            ]
                        ),
                        iam.PolicyStatement(
                            effect=iam.Effect.ALLOW,
                            actions=[
                                "kms:Encrypt",
                                "kms:Decrypt",
                                "kms:GenerateDataKey"
                            ],
                            resources=[
                                self.video_encryption_key.key_arn,
                                self.database_encryption_key.key_arn
                            ]
                        ),
                        iam.PolicyStatement(
                            effect=iam.Effect.ALLOW,
                            actions=[
                                "dynamodb:GetItem",
                                "dynamodb:UpdateItem",
                                "dynamodb:PutItem",
                                "dynamodb:Query",
                                "dynamodb:Scan"
                            ],
                            resources=[
                                f"arn:aws:dynamodb:{self.region}:{self.account}:table/stream-metadata-{self.environment_name}",
                                f"arn:aws:dynamodb:{self.region}:{self.account}:table/recording-sessions-{self.environment_name}",
                                f"arn:aws:dynamodb:{self.region}:{self.account}:table/*",
                                f"arn:aws:dynamodb:{self.region}:{self.account}:table/*/index/*"
                            ]
                        ),
                        iam.PolicyStatement(
                            effect=iam.Effect.ALLOW,
                            actions=[
                                "sqs:SendMessage",
                                "sqs:ReceiveMessage",
                                "sqs:DeleteMessage",
                                "sqs:GetQueueAttributes"
                            ],
                            resources=[
                                f"arn:aws:sqs:{self.region}:{self.account}:video-processing-queue-{self.environment_name}",
                                f"arn:aws:sqs:{self.region}:{self.account}:video-dead-letter-queue-{self.environment_name}"
                            ]
                        ),
                        iam.PolicyStatement(
                            effect=iam.Effect.ALLOW,
                            actions=[
                                "events:PutEvents"
                            ],
                            resources=["*"]
                        ),
                        iam.PolicyStatement(
                            effect=iam.Effect.ALLOW,
                            actions=[
                                "xray:PutTraceSegments",
                                "xray:PutTelemetryRecords"
                            ],
                            resources=["*"]
                        )
                    ]
                )
            }
        )

        # Role for storage tiering Lambda
        self.storage_tiering_role = iam.Role(
            self,
            "StorageTieringRole",
            assumed_by=iam.ServicePrincipal("lambda.amazonaws.com"),
            description="IAM role for storage tiering Lambda function",
            inline_policies={
                "StorageTieringPolicy": iam.PolicyDocument(
                    statements=[
                        iam.PolicyStatement(
                            effect=iam.Effect.ALLOW,
                            actions=[
                                "logs:CreateLogGroup",
                                "logs:CreateLogStream",
                                "logs:PutLogEvents"
                            ],
                            resources=["arn:aws:logs:*:*:*"]
                        ),
                        iam.PolicyStatement(
                            effect=iam.Effect.ALLOW,
                            actions=[
                                "s3:GetObject",
                                "s3:PutObject",
                                "s3:RestoreObject"
                            ],
                            resources=[
                                f"arn:aws:s3:::video-stream-archive-{self.account}/*"
                            ]
                        ),
                        iam.PolicyStatement(
                            effect=iam.Effect.ALLOW,
                            actions=[
                                "s3:ListBucket",
                                "s3:GetBucketLocation",
                                "s3:GetObjectVersion"
                            ],
                            resources=[
                                f"arn:aws:s3:::video-stream-archive-{self.account}"
                            ]
                        ),
                        iam.PolicyStatement(
                            effect=iam.Effect.ALLOW,
                            actions=[
                                "cloudwatch:GetMetricStatistics",
                                "cloudwatch:ListMetrics"
                            ],
                            resources=["*"]
                        ),
                        iam.PolicyStatement(
                            effect=iam.Effect.ALLOW,
                            actions=[
                                "dynamodb:GetItem",
                                "dynamodb:UpdateItem",
                                "dynamodb:Query"
                            ],
                            resources=[
                                f"arn:aws:dynamodb:{self.region}:{self.account}:table/recording-sessions-{self.environment_name}",
                                f"arn:aws:dynamodb:{self.region}:{self.account}:table/*/index/*"
                            ]
                        )
                    ]
                )
            }
        )

        # Role for error handling Lambda
        self.error_handling_role = iam.Role(
            self,
            "ErrorHandlingRole",
            assumed_by=iam.ServicePrincipal("lambda.amazonaws.com"),
            description="IAM role for error handling Lambda function",
            inline_policies={
                "ErrorHandlingPolicy": iam.PolicyDocument(
                    statements=[
                        iam.PolicyStatement(
                            effect=iam.Effect.ALLOW,
                            actions=[
                                "logs:CreateLogGroup",
                                "logs:CreateLogStream",
                                "logs:PutLogEvents"
                            ],
                            resources=["arn:aws:logs:*:*:*"]
                        ),
                        iam.PolicyStatement(
                            effect=iam.Effect.ALLOW,
                            actions=[
                                "sns:Publish"
                            ],
                            resources=[
                                f"arn:aws:sns:{self.region}:{self.account}:video-archiving-alerts-{self.environment_name}"
                            ]
                        ),
                        iam.PolicyStatement(
                            effect=iam.Effect.ALLOW,
                            actions=[
                                "dynamodb:GetItem",
                                "dynamodb:UpdateItem",
                                "dynamodb:PutItem"
                            ],
                            resources=[
                                f"arn:aws:dynamodb:{self.region}:{self.account}:table/error-log-{self.environment_name}"
                            ]
                        ),
                        iam.PolicyStatement(
                            effect=iam.Effect.ALLOW,
                            actions=[
                                "sqs:SendMessage",
                                "sqs:ReceiveMessage",
                                "sqs:DeleteMessage"
                            ],
                            resources=[
                                f"arn:aws:sqs:{self.region}:{self.account}:video-dead-letter-queue-{self.environment_name}"
                            ]
                        )
                    ]
                )
            }
        )

        # Create outputs for the KMS keys
        CfnOutput(
            self,
            "VideoEncryptionKeyArn",
            value=self.video_encryption_key.key_arn,
            description="ARN of the video encryption KMS key",
            export_name=f"{self.environment_name}-VideoEncryptionKeyArn"
        )

        CfnOutput(
            self,
            "DatabaseEncryptionKeyArn",
            value=self.database_encryption_key.key_arn,
            description="ARN of the database encryption KMS key",
            export_name=f"{self.environment_name}-DatabaseEncryptionKeyArn"
        )

        CfnOutput(
            self,
            "ConfigEncryptionKeyArn",
            value=self.config_encryption_key.key_arn,
            description="ARN of the configuration encryption KMS key",
            export_name=f"{self.environment_name}-ConfigEncryptionKeyArn"
        )

        CfnOutput(
            self,
            "LogsEncryptionKeyArn",
            value=self.logs_encryption_key.key_arn,
            description="ARN of the logs encryption KMS key",
            export_name=f"{self.environment_name}-LogsEncryptionKeyArn"
        )