from aws_cdk import (
    Stack,
    RemovalPolicy,
    aws_ssm as ssm,
    aws_secretsmanager as secretsmanager,
    aws_iam as iam,
    CfnOutput,
    Duration
)
from constructs import Construct


class ConfigurationStack(Stack):
    """
    Configuration management stack providing Parameter Store and Secrets Manager.
    Includes environment-specific configurations and secure credential storage.
    """

    def __init__(self, scope: Construct, construct_id: str, 
                 environment_name: str = "dev",
                 encryption_key=None,
                 **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        self.environment_name = environment_name
        self.encryption_key = encryption_key
        
        # Create configuration resources
        self._create_ssm_parameters()
        self._create_secrets()
        self._create_configuration_documents()

    def _create_ssm_parameters(self):
        """Create SSM Parameters for application configuration"""

        # Application settings
        self.app_config_parameter = ssm.StringParameter(
            self,
            "AppConfigParameter",
            parameter_name=f"/video-archiving/{self.environment_name}/app/config",
            string_value='{"log_level": "INFO", "max_concurrent_recordings": 10, "default_retention_days": 2555}',
            description="Application configuration for video archiving",
            tier=ssm.ParameterTier.INTELLIGENT_TIERING,
            simple_name=False
        )

        # Recording settings
        self.recording_settings_parameter = ssm.StringParameter(
            self,
            "RecordingSettingsParameter",
            parameter_name=f"/video-archiving/{self.environment_name}/recording/settings",
            string_value='{"max_duration_hours": 24, "segment_duration_seconds": 300, "quality": "1080p", "format": "mp4"}',
            description="Default recording settings",
            tier=ssm.ParameterTier.INTELLIGENT_TIERING,
            simple_name=False
        )

        # Storage settings
        self.storage_settings_parameter = ssm.StringParameter(
            self,
            "StorageSettingsParameter",
            parameter_name=f"/video-archiving/{self.environment_name}/storage/settings",
            string_value='{"standard_days": 30, "ia_days": 90, "glacier_days": 365, "enable_intelligent_tiering": true}',
            description="Storage lifecycle settings",
            tier=ssm.ParameterTier.INTELLIGENT_TIERING,
            simple_name=False
        )

        # Platform API configurations
        self.youtube_config_parameter = ssm.StringParameter(
            self,
            "YouTubeConfigParameter",
            parameter_name=f"/video-archiving/{self.environment_name}/platforms/youtube/config",
            string_value='{"api_version": "v3", "max_results": 50, "poll_interval_seconds": 60}',
            description="YouTube API configuration",
            tier=ssm.ParameterTier.INTELLIGENT_TIERING,
            simple_name=False
        )

        self.twitch_config_parameter = ssm.StringParameter(
            self,
            "TwitchConfigParameter",
            parameter_name=f"/video-archiving/{self.environment_name}/platforms/twitch/config",
            string_value='{"api_version": "helix", "max_results": 100, "poll_interval_seconds": 30}',
            description="Twitch API configuration",
            tier=ssm.ParameterTier.INTELLIGENT_TIERING,
            simple_name=False
        )

        self.facebook_config_parameter = ssm.StringParameter(
            self,
            "FacebookConfigParameter",
            parameter_name=f"/video-archiving/{self.environment_name}/platforms/facebook/config",
            string_value='{"api_version": "v10.0", "max_results": 25, "poll_interval_seconds": 60}',
            description="Facebook Live API configuration",
            tier=ssm.ParameterTier.INTELLIGENT_TIERING,
            simple_name=False
        )

        # Monitoring settings
        self.monitoring_settings_parameter = ssm.StringParameter(
            self,
            "MonitoringSettingsParameter",
            parameter_name=f"/video-archiving/{self.environment_name}/monitoring/settings",
            string_value='{"enable_detailed_metrics": true, "alert_threshold_error_rate": 5, "health_check_interval_seconds": 300}',
            description="Monitoring and alerting settings",
            tier=ssm.ParameterTier.INTELLIGENT_TIERING,
            simple_name=False
        )

        # Performance settings
        self.performance_settings_parameter = ssm.StringParameter(
            self,
            "PerformanceSettingsParameter",
            parameter_name=f"/video-archiving/{self.environment_name}/performance/settings",
            string_value='{"lambda_memory_mb": 1024, "lambda_timeout_seconds": 900, "batch_size": 10}',
            description="Performance tuning settings",
            tier=ssm.ParameterTier.INTELLIGENT_TIERING,
            simple_name=False
        )

        # Feature flags
        self.feature_flags_parameter = ssm.StringParameter(
            self,
            "FeatureFlagsParameter",
            parameter_name=f"/video-archiving/{self.environment_name}/feature-flags",
            string_value='{"enable_auto_transcoding": true, "enable_metadata_extraction": true, "enable_smart_tiering": true, "enable_webhooks": true}',
            description="Feature flags for video archiving system",
            tier=ssm.ParameterTier.INTELLIGENT_TIERING,
            simple_name=False
        )

        # Network settings
        self.network_settings_parameter = ssm.StringParameter(
            self,
            "NetworkSettingsParameter",
            parameter_name=f"/video-archiving/{self.environment_name}/network/settings",
            string_value='{"timeout_seconds": 30, "retry_attempts": 3, "backoff_multiplier": 2}',
            description="Network and retry settings",
            tier=ssm.ParameterTier.INTELLIGENT_TIERING,
            simple_name=False
        )

    def _create_secrets(self):
        """Create Secrets Manager secrets for sensitive data"""

        # YouTube API credentials
        self.youtube_credentials_secret = secretsmanager.Secret(
            self,
            "YouTubeCredentialsSecret",
            secret_name=f"video-archiving-{self.environment_name}-youtube-credentials",
            description="YouTube API credentials for video archiving",
            secret_string='{"client_id": "", "client_secret": "", "api_key": ""}',
            encryption_key=self.encryption_key,
            removal_policy=RemovalPolicy.RETAIN if self.environment_name == "prod" else RemovalPolicy.DESTROY
        )

        # Twitch API credentials
        self.twitch_credentials_secret = secretsmanager.Secret(
            self,
            "TwitchCredentialsSecret",
            secret_name=f"video-archiving-{self.environment_name}-twitch-credentials",
            description="Twitch API credentials for video archiving",
            secret_string='{"client_id": "", "client_secret": "", "access_token": ""}',
            encryption_key=self.encryption_key,
            removal_policy=RemovalPolicy.RETAIN if self.environment_name == "prod" else RemovalPolicy.DESTROY
        )

        # Facebook API credentials
        self.facebook_credentials_secret = secretsmanager.Secret(
            self,
            "FacebookCredentialsSecret",
            secret_name=f"video-archiving-{self.environment_name}-facebook-credentials",
            description="Facebook API credentials for video archiving",
            secret_string='{"app_id": "", "app_secret": "", "access_token": ""}',
            encryption_key=self.encryption_key,
            removal_policy=RemovalPolicy.RETAIN if self.environment_name == "prod" else RemovalPolicy.DESTROY
        )

        # Database credentials (if needed)
        self.database_credentials_secret = secretsmanager.Secret(
            self,
            "DatabaseCredentialsSecret",
            secret_name=f"video-archiving-{self.environment_name}-database-credentials",
            description="Database connection credentials for video archiving",
            secret_string='{"username": "", "password": "", "host": "", "port": "", "database": ""}',
            encryption_key=self.encryption_key,
            removal_policy=RemovalPolicy.RETAIN if self.environment_name == "prod" else RemovalPolicy.DESTROY
        )

        # External service credentials
        self.external_service_credentials_secret = secretsmanager.Secret(
            self,
            "ExternalServiceCredentialsSecret",
            secret_name=f"video-archiving-{self.environment_name}-external-service-credentials",
            description="External service credentials for video archiving",
            secret_string='{"notification_webhook_url": "", "analytics_api_key": "", "backup_service_key": ""}',
            encryption_key=self.encryption_key,
            removal_policy=RemovalPolicy.RETAIN if self.environment_name == "prod" else RemovalPolicy.DESTROY
        )

        # Webhook signing secrets
        self.webhook_secrets_secret = secretsmanager.Secret(
            self,
            "WebhookSecretsSecret",
            secret_name=f"video-archiving-{self.environment_name}-webhook-secrets",
            description="Webhook signing secrets for video platforms",
            secret_string='{"youtube_secret": "", "twitch_secret": "", "facebook_secret": ""}',
            encryption_key=self.encryption_key,
            removal_policy=RemovalPolicy.RETAIN if self.environment_name == "prod" else RemovalPolicy.DESTROY
        )

    def _create_configuration_documents(self):
        """Create SSM Documents for configuration management"""

        # Configuration validation document
        self.config_validation_document = ssm.CfnDocument(
            self,
            "ConfigValidationDocument",
            document_type="Command",
            name=f"video-archiving-{self.environment_name}-config-validation",
            content={
                "schemaVersion": "2.2",
                "description": "Validate video archiving configuration",
                "parameters": {
                    "EnvironmentName": {
                        "type": "String",
                        "description": "Environment name",
                        "default": self.environment_name
                    }
                },
                "mainSteps": [
                    {
                        "action": "aws:runShellScript",
                        "name": "validateConfiguration",
                        "inputs": {
                            "runCommand": [
                                "echo 'Validating video archiving configuration for {{ EnvironmentName }}'",
                                "aws ssm get-parameter --name \"/video-archiving/{{ EnvironmentName }}/app/config\" --query 'Parameter.Value' --output text",
                                "aws ssm get-parameter --name \"/video-archiving/{{ EnvironmentName }}/recording/settings\" --query 'Parameter.Value' --output text"
                            ]
                        }
                    }
                ]
            }
        )

        # Configuration backup document
        self.config_backup_document = ssm.CfnDocument(
            self,
            "ConfigBackupDocument",
            document_type="Command",
            name=f"video-archiving-{self.environment_name}-config-backup",
            content={
                "schemaVersion": "2.2",
                "description": "Backup video archiving configuration",
                "parameters": {
                    "EnvironmentName": {
                        "type": "String",
                        "description": "Environment name",
                        "default": self.environment_name
                    },
                    "BackupBucket": {
                        "type": "String",
                        "description": "S3 bucket for configuration backup",
                        "default": f"video-archiving-config-backup-{self.account}-{self.environment_name}"
                    }
                },
                "mainSteps": [
                    {
                        "action": "aws:runShellScript",
                        "name": "backupConfiguration",
                        "inputs": {
                            "runCommand": [
                                "echo 'Backing up video archiving configuration for {{ EnvironmentName }}'",
                                "aws ssm get-parameters-by-path --path \"/video-archiving/{{ EnvironmentName }}/\" --recursive --query 'Parameters[*].[Name,Value]' --output text > /tmp/config-backup.txt",
                                "aws s3 cp /tmp/config-backup.txt s3://{{ BackupBucket }}/config-backups/$(date +%Y%m%d-%H%M%S)-config-backup.txt"
                            ]
                        }
                    }
                ]
            }
        )

        # Configuration restore document
        self.config_restore_document = ssm.CfnDocument(
            self,
            "ConfigRestoreDocument",
            document_type="Command",
            name=f"video-archiving-{self.environment_name}-config-restore",
            content={
                "schemaVersion": "2.2",
                "description": "Restore video archiving configuration",
                "parameters": {
                    "EnvironmentName": {
                        "type": "String",
                        "description": "Environment name",
                        "default": self.environment_name
                    },
                    "BackupFile": {
                        "type": "String",
                        "description": "S3 path to configuration backup file",
                        "default": ""
                    }
                },
                "mainSteps": [
                    {
                        "action": "aws:runShellScript",
                        "name": "restoreConfiguration",
                        "inputs": {
                            "runCommand": [
                                "echo 'Restoring video archiving configuration for {{ EnvironmentName }}'",
                                "aws s3 cp {{ BackupFile }} /tmp/config-restore.txt",
                                "while IFS=$'\\t' read -r name value; do aws ssm put-parameter --name \"$name\" --value \"$value\" --overwrite; done < /tmp/config-restore.txt"
                            ]
                        }
                    }
                ]
            }
        )

        # Health check document
        self.health_check_document = ssm.CfnDocument(
            self,
            "HealthCheckDocument",
            document_type="Command",
            name=f"video-archiving-{self.environment_name}-health-check",
            content={
                "schemaVersion": "2.2",
                "description": "Health check for video archiving system",
                "parameters": {
                    "EnvironmentName": {
                        "type": "String",
                        "description": "Environment name",
                        "default": self.environment_name
                    }
                },
                "mainSteps": [
                    {
                        "action": "aws:runShellScript",
                        "name": "healthCheck",
                        "inputs": {
                            "runCommand": [
                                "echo 'Running health check for video archiving system - {{ EnvironmentName }}'",
                                "aws lambda get-function-configuration --function-name \"video-stream-detection-{{ EnvironmentName }}\"",
                                "aws lambda get-function-configuration --function-name \"video-ingestion-{{ EnvironmentName }}\"",
                                "aws dynamodb describe-table --table-name \"stream-metadata-{{ EnvironmentName }}\"",
                                "aws s3 ls \"s3://video-stream-archive-{{ self.account }}-{{ EnvironmentName }}\""
                            ]
                        }
                    }
                ]
            }
        )

    def _create_configuration_outputs(self):
        """Create CloudFormation outputs for configuration resources"""

        # SSM Parameter outputs
        ssm_parameters = [
            ("AppConfigParameter", self.app_config_parameter.parameter_name, "Application configuration parameter"),
            ("RecordingSettingsParameter", self.recording_settings_parameter.parameter_name, "Recording settings parameter"),
            ("StorageSettingsParameter", self.storage_settings_parameter.parameter_name, "Storage settings parameter"),
            ("YouTubeConfigParameter", self.youtube_config_parameter.parameter_name, "YouTube configuration parameter"),
            ("TwitchConfigParameter", self.twitch_config_parameter.parameter_name, "Twitch configuration parameter"),
            ("FacebookConfigParameter", self.facebook_config_parameter.parameter_name, "Facebook configuration parameter"),
            ("MonitoringSettingsParameter", self.monitoring_settings_parameter.parameter_name, "Monitoring settings parameter"),
            ("FeatureFlagsParameter", self.feature_flags_parameter.parameter_name, "Feature flags parameter")
        ]

        for output_id, parameter_name, description in ssm_parameters:
            CfnOutput(
                self,
                output_id,
                value=parameter_name,
                description=description,
                export_name=f"{self.environment_name}-{output_id}"
            )

        # Secrets outputs
        secrets = [
            ("YouTubeCredentialsSecretArn", self.youtube_credentials_secret.secret_arn, "YouTube credentials secret"),
            ("TwitchCredentialsSecretArn", self.twitch_credentials_secret.secret_arn, "Twitch credentials secret"),
            ("FacebookCredentialsSecretArn", self.facebook_credentials_secret.secret_arn, "Facebook credentials secret"),
            ("DatabaseCredentialsSecretArn", self.database_credentials_secret.secret_arn, "Database credentials secret"),
            ("WebhookSecretsSecretArn", self.webhook_secrets_secret.secret_arn, "Webhook secrets secret")
        ]

        for output_id, secret_arn, description in secrets:
            CfnOutput(
                self,
                output_id,
                value=secret_arn,
                description=description,
                export_name=f"{self.environment_name}-{output_id}"
            )

        # SSM Document outputs
        documents = [
            ("ConfigValidationDocumentName", self.config_validation_document.ref, "Configuration validation document"),
            ("ConfigBackupDocumentName", self.config_backup_document.ref, "Configuration backup document"),
            ("ConfigRestoreDocumentName", self.config_restore_document.ref, "Configuration restore document"),
            ("HealthCheckDocumentName", self.health_check_document.ref, "Health check document")
        ]

        for output_id, document_name, description in documents:
            CfnOutput(
                self,
                output_id,
                value=document_name,
                description=description,
                export_name=f"{self.environment_name}-{output_id}"
            )