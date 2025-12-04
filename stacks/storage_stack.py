from aws_cdk import (
    Stack,
    RemovalPolicy,
    aws_s3 as s3,
    aws_s3_deployment as s3deploy,
    aws_iam as iam,
    CfnOutput,
    Duration
)
from constructs import Construct


class StorageStack(Stack):
    """
    Storage stack providing S3 buckets with lifecycle policies for video storage.
    Implements intelligent storage tiering and cross-region replication.
    """

    def __init__(self, scope: Construct, construct_id: str, 
                 environment_name: str = "dev",
                 encryption_key=None,
                 backup_region: str = "us-west-2",
                 enable_cross_region_replication: bool = True,
                 **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        self.environment_name = environment_name
        self.encryption_key = encryption_key
        self.backup_region = backup_region
        self.enable_cross_region_replication = enable_cross_region_replication
        
        # Create S3 buckets
        self._create_s3_buckets()

    def _create_s3_buckets(self):
        """Create S3 buckets with appropriate configurations"""

        # Primary video storage bucket
        self.video_bucket = s3.Bucket(
            self,
            "VideoStorageBucket",
            bucket_name=f"video-stream-archive-{self.account}-{self.environment_name}",
            encryption=s3.BucketEncryption.KMS,
            encryption_key=self.encryption_key,
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            versioned=True,
            removal_policy=RemovalPolicy.RETAIN if self.environment_name == "prod" else RemovalPolicy.DESTROY,
            lifecycle_rules=[
                s3.LifecycleRule(
                    id="VideoFilesLifecycle",
                    enabled=True,
                    prefix="recordings/",
                    transitions=[
                        s3.Transition(
                            storage_class=s3.StorageClass.STANDARD_IA,
                            transition_after=Duration.days(30)
                        ),
                        s3.Transition(
                            storage_class=s3.StorageClass.GLACIER_INSTANT_RETRIEVAL,
                            transition_after=Duration.days(90)
                        ),
                        s3.Transition(
                            storage_class=s3.StorageClass.DEEP_ARCHIVE,
                            transition_after=Duration.days(365)
                        )
                    ],
                    expiration=Duration.days(2555)  # 7 years
                ),
                s3.LifecycleRule(
                    id="MetadataLifecycle",
                    enabled=True,
                    prefix="metadata/",
                    expiration=Duration.days(2555)  # 7 years
                ),
                s3.LifecycleRule(
                    id="TemporaryFilesLifecycle",
                    enabled=True,
                    prefix="temp/",
                    expiration=Duration.days(1)  # Clean up temporary files after 1 day
                ),
                s3.LifecycleRule(
                    id="SegmentFilesLifecycle",
                    enabled=True,
                    prefix="segments/",
                    transitions=[
                        s3.Transition(
                            storage_class=s3.StorageClass.STANDARD_IA,
                            transition_after=Duration.days(7)
                        ),
                        s3.Transition(
                            storage_class=s3.StorageClass.GLACIER_INSTANT_RETRIEVAL,
                            transition_after=Duration.days(30)
                        ),
                        s3.Transition(
                            storage_class=s3.StorageClass.DEEP_ARCHIVE,
                            transition_after=Duration.days(90)
                        )
                    ],
                    expiration=Duration.days(1825)  # 5 years
                )
            ],
            event_bridge_enabled=True,
            intelligent_tiering_configurations=[
                s3.IntelligentTieringConfiguration(
                    name="VideoIntelligentTiering",
                    prefix="recordings/",
                    status=s3.IntelligentTieringStatus.ENABLED
                )
            ]
        )

        # Backup bucket for cross-region replication
        if self.enable_cross_region_replication:
            self.backup_bucket = s3.Bucket(
                self,
                "VideoBackupBucket",
                bucket_name=f"video-stream-archive-backup-{self.account}-{self.environment_name}",
                encryption=s3.BucketEncryption.KMS,
                block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
                versioned=True,
                removal_policy=RemovalPolicy.RETAIN if self.environment_name == "prod" else RemovalPolicy.DESTROY,
                lifecycle_rules=[
                    s3.LifecycleRule(
                        id="BackupLifecycle",
                        enabled=True,
                        transitions=[
                            s3.Transition(
                                storage_class=s3.StorageClass.STANDARD_IA,
                                transition_after=Duration.days(30)
                            ),
                            s3.Transition(
                                storage_class=s3.StorageClass.GLACIER,
                                transition_after=Duration.days(90)
                            ),
                            s3.Transition(
                                storage_class=s3.StorageClass.DEEP_ARCHIVE,
                                transition_after=Duration.days(365)
                            )
                        ],
                        expiration=Duration.days(2555)  # 7 years
                    )
                ]
            )

            # Set up cross-region replication
            self.video_bucket.add_replication_configuration(
                self.backup_bucket,
                storage_class=s3.StorageClass.STANDARD
            )

        # Thumbnails and previews bucket
        self.thumbnails_bucket = s3.Bucket(
            self,
            "ThumbnailsBucket",
            bucket_name=f"video-thumbnails-{self.account}-{self.environment_name}",
            encryption=s3.BucketEncryption.KMS,
            encryption_key=self.encryption_key,
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            versioned=True,
            removal_policy=RemovalPolicy.RETAIN if self.environment_name == "prod" else RemovalPolicy.DESTROY,
            lifecycle_rules=[
                s3.LifecycleRule(
                    id="ThumbnailsLifecycle",
                    enabled=True,
                    transitions=[
                        s3.Transition(
                            storage_class=s3.StorageClass.STANDARD_IA,
                            transition_after=Duration.days(7)
                        ),
                        s3.Transition(
                            storage_class=s3.StorageClass.GLACIER_INSTANT_RETRIEVAL,
                            transition_after=Duration.days(30)
                        )
                    ],
                    expiration=Duration.days(365)  # 1 year
                )
            ],
            cors=[
                s3.CorsRule(
                    allowed_methods=[s3.HttpMethods.GET],
                    allowed_origins=["*"],
                    allowed_headers=["*"],
                    max_age=3000
                )
            ]
        )

        # Logs bucket for application logs
        self.logs_bucket = s3.Bucket(
            self,
            "LogsBucket",
            bucket_name=f"video-archiving-logs-{self.account}-{self.environment_name}",
            encryption=s3.BucketEncryption.KMS,
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            versioned=True,
            removal_policy=RemovalPolicy.RETAIN if self.environment_name == "prod" else RemovalPolicy.DESTROY,
            lifecycle_rules=[
                s3.LifecycleRule(
                    id="LogsLifecycle",
                    enabled=True,
                    transitions=[
                        s3.Transition(
                            storage_class=s3.StorageClass.STANDARD_IA,
                            transition_after=Duration.days(30)
                        ),
                        s3.Transition(
                            storage_class=s3.StorageClass.GLACIER,
                            transition_after=Duration.days(90)
                        )
                    ],
                    expiration=Duration.days(400)  # ~1 year and 1 month
                )
            ]
        )

        # Create bucket policies for access control
        self._create_bucket_policies()

        # Deploy initial bucket configuration
        self._deploy_bucket_configuration()

    def _create_bucket_policies(self):
        """Create bucket policies for access control"""

        # Video bucket policy - restrict access to specific roles
        self.video_bucket.add_to_resource_policy(
            iam.PolicyStatement(
                effect=iam.Effect.DENY,
                principals=[iam.AnyPrincipal()],
                actions=["s3:*"],
                resources=[
                    self.video_bucket.bucket_arn,
                    f"{self.video_bucket.bucket_arn}/*"
                ],
                conditions={
                    "StringNotEquals": {
                        "aws:PrincipalTag/Project": "VideoStreamArchiving"
                    }
                }
            )
        )

        # Logs bucket policy - allow CloudWatch to write logs
        self.logs_bucket.add_to_resource_policy(
            iam.PolicyStatement(
                effect=iam.Effect.ALLOW,
                principals=[iam.ServicePrincipal("logs.amazonaws.com")],
                actions=["s3:PutObject"],
                resources=[f"{self.logs_bucket.bucket_arn}/*"],
                conditions={
                    "StringEquals": {
                        "s3:x-amz-acl": "bucket-owner-full-control"
                    }
                }
            )
        )

        # Thumbnails bucket policy - allow public read for thumbnails
        self.thumbnails_bucket.add_to_resource_policy(
            iam.PolicyStatement(
                effect=iam.Effect.ALLOW,
                principals=[iam.AnyPrincipal()],
                actions=["s3:GetObject"],
                resources=[f"{self.thumbnails_bucket.bucket_arn}/*"],
                conditions={
                    "StringEquals": {
                        "s3:prefix": ["thumbnails/*", "previews/*"]
                    }
                }
            )
        )

    def _deploy_bucket_configuration(self):
        """Deploy initial configuration files to buckets"""

        # Deploy bucket structure configuration
        s3deploy.BucketDeployment(
            self,
            "DeployBucketStructure",
            sources=[s3deploy.Source.asset("../config/bucket-structure")],
            destination_bucket=self.video_bucket,
            destination_key_prefix="config/",
            retain_on_delete=False
        )

        # Deploy README files to buckets
        s3deploy.BucketDeployment(
            self,
            "DeployReadmeFiles",
            sources=[s3deploy.Source.asset("../config/readmes")],
            destination_bucket=self.video_bucket,
            retain_on_delete=False
        )

        s3deploy.BucketDeployment(
            self,
            "DeployThumbnailsReadme",
            sources=[s3deploy.Source.asset("../config/thumbnails-readme")],
            destination_bucket=self.thumbnails_bucket,
            retain_on_delete=False
        )

    def grant_read_write_permissions(self, role: iam.Role):
        """Grant read/write permissions to a role for video operations"""
        
        # Grant permissions for video bucket
        self.video_bucket.grant_read_write(role)
        
        # Grant permissions for thumbnails bucket
        self.thumbnails_bucket.grant_read_write(role)
        
        # Grant read permissions for logs bucket
        self.logs_bucket.grant_read(role)

    def grant_read_permissions(self, role: iam.Role):
        """Grant read-only permissions to a role"""
        
        # Grant read permissions for video bucket
        self.video_bucket.grant_read(role)
        
        # Grant read permissions for thumbnails bucket
        self.thumbnails_bucket.grant_read(role)
        
        # Grant read permissions for logs bucket
        self.logs_bucket.grant_read(role)

    # Create outputs
    CfnOutput(
        self,
        "VideoStorageBucketName",
        value=self.video_bucket.bucket_name,
        description="Name of the primary video storage bucket",
        export_name=f"{self.environment_name}-VideoStorageBucketName"
    )

    CfnOutput(
        self,
        "ThumbnailsBucketName",
        value=self.thumbnails_bucket.bucket_name,
        description="Name of the thumbnails bucket",
        export_name=f"{self.environment_name}-ThumbnailsBucketName"
    )

    CfnOutput(
        self,
        "LogsBucketName",
        value=self.logs_bucket.bucket_name,
        description="Name of the logs bucket",
        export_name=f"{self.environment_name}-LogsBucketName"
    )

    if self.enable_cross_region_replication:
        CfnOutput(
            self,
            "BackupBucketName",
            value=self.backup_bucket.bucket_name,
            description="Name of the backup bucket",
            export_name=f"{self.environment_name}-BackupBucketName"
        )