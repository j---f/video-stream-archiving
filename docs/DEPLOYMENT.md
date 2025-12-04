# Deployment Guide

This guide provides step-by-step instructions for deploying the video stream archiving system to AWS.

## 🚋 Prerequisites

### AWS Account Requirements

- AWS CLI configured with appropriate permissions
- AWS CDK installed (`npm install -g aws-cdk`)
- Node.js 16+ installed
- Python 3.9+ installed

### Required Permissions

The deployment process requires the following AWS permissions:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": [
        "cloudformation:*",
        "iam:*",
        "lambda:*",
        "s3:*",
        "dynamodb:*",
        "events:*",
        "logs:*",
        "ssm:*",
        "secretsmanager:*",
        "kms:*",
        "cloudwatch:*",
        "iam:PassRole"
      ],
      "Resource": "*"
    }
  ]
}
```

### Local Development Setup

```bash
# Clone repository
git clone <repository-url>
cd video-stream-archiving

# Install Python dependencies
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
pip install -r requirements-dev.txt

# Install Node.js dependencies
npm install

# Bootstrap CDK (first time only)
cdk bootstrap aws://ACCOUNT-ID/REGION
```

## 🏗️ Infrastructure Deployment

### 1. Configure Environment

Create environment-specific configuration files:

```bash
# Development
cp config/environments/dev.example.json config/environments/dev.json

# Staging
cp config/environments/staging.example.json config/environments/staging.json

# Production
cp config/environments/prod.example.json config/environments/prod.json
```

Edit the configuration files with your specific values:

```json
{
  "environment": "dev",
  "awsRegion": "us-east-1",
  "accounts": {
    "dev": "123456789012",
    "staging": "123456789012",
    "prod": "123456789012"
  },
  "domains": {
    "api": "api-dev.example.com",
    "cdn": "cdn-dev.example.com"
  },
  "stacks": {
    "videoArchiving": {
      "description": "Video Archiving System - Development",
      "terminationProtection": true
    }
  }
}
```

### 2. Deploy Infrastructure

Use the deployment script for automated deployment:

```bash
# Deploy to development
./deploy.sh dev

# Deploy to staging
./deploy.sh staging

# Deploy to production
./deploy.sh prod

# Dry run (preview changes without deploying)
./deploy.sh prod --dry-run
```

Or deploy manually using CDK:

```bash
# Synthesize CloudFormation template
cdk synth --all --outputs-file ./cdk-outputs.json

# Deploy all stacks
cdk deploy --all --require-approval never --outputs-file ./cdk-outputs.json

# Deploy specific stack
cdk deploy VideoArchivingMainStack --require-approval never
```

### 3. Verify Deployment

```bash
# Check stack status
aws cloudformation describe-stacks --stack-name VideoArchivingDevStack

# Check deployed resources
aws cloudformation list-stack-resources --stack-name VideoArchivingDevStack

# Get outputs
aws cloudformation describe-stacks --stack-name VideoArchivingDevStack --query 'Stacks[0].Outputs'
```

## 🔧 Configuration

### SSM Parameter Store Configuration

After deployment, configure the system using SSM Parameter Store:

```bash
# Configure platform API keys
aws ssm put-parameter \
  --name "/video-archiving/prod/platforms/youtube/api_key" \
  --value "your-youtube-api-key" \
  --type SecureString \
  --description "YouTube Data API v3 key"

aws ssm put-parameter \
  --name "/video-archiving/prod/platforms/twitch/client_id" \
  --value "your-twitch-client-id" \
  --type String \
  --description "Twitch client ID"

aws ssm put-parameter \
  --name "/video-archiving/prod/platforms/twitch/client_secret" \
  --value "your-twitch-client-secret" \
  --type SecureString \
  --description "Twitch client secret"

# Configure channels
aws ssm put-parameter \
  --name "/video-archiving/prod/channels" \
  --value "$(cat config/channels.json)" \
  --type StringList \
  --description "Monitored channels configuration"
```

### Secrets Manager Configuration

For sensitive credentials like API secrets:

```bash
# Store platform credentials
aws secretsmanager create-secret \
  --name video-archiving/prod-credentials \
  --secret-string '{"youtube": {"api_key": "your-key"}, "twitch": {"client_id": "id", "client_secret": "secret"}}' \
  --description "Platform API credentials"
```

## 📦 Lambda Function Deployment

### Build Lambda Layers

```bash
# Build layers
cd layers
chmod +x build_layers.sh
./build_layers.sh

# Deploy layers
./build_layers.sh deploy <your-layer-bucket> us-east-1
```

### Deploy Lambda Functions

```bash
# Package Lambda functions
cd lambda
for function in stream_detection video_ingestion metadata_processing; do
  cd $function
  zip -r ../${function}.zip .
  cd ..
done

# Deploy functions
aws lambda update-function-code \
  --function-name video-stream-detection-prod \
  --zip-file fileb://stream_detection.zip \
  --s3-bucket your-deployment-bucket \
  --s3-key lambda/stream_detection.zip

aws lambda update-function-code \
  --function-name video-ingestion-prod \
  --zip-file fileb://video_ingestion.zip \
  --s3-bucket your-deployment-bucket \
  --s3-key lambda/video_ingestion.zip

aws lambda update-function-code \
  --function-name metadata-processing-prod \
  --zip-file fileb://metadata_processing.zip \
  --s3-bucket your-deployment-bucket \
  --s3-key lambda/metadata_processing.zip
```

### Configure Lambda Functions

```bash
# Set environment variables
aws lambda update-function-configuration \
  --function-name video-stream-detection-prod \
  --environment Variables '{
    Variables=[
      {Key=ENVIRONMENT, Value=production},
      {Key=AWS_REGION, Value=us-east-1},
      {Key=DYNAMODB_TABLE, Value=video-archiving-prod},
      {Key=VIDEO_BUCKET, Value=video-archive-prod},
      {Key=EVENT_BUS_NAME, Value=video-archiving-prod}
    ]
  }'

# Set memory and timeout
aws lambda update-function-configuration \
  --function-name video-stream-detection-prod \
  --memory-size 512 \
  --timeout 300

# Configure layers
aws lambda update-function-configuration \
  --function-name video-stream-detection-prod \
  --layers 'arn:aws:lambda:us-east-1:123456789012:layer:video-archiving-common,arn:aws:lambda:us-east-1:123456789012:layer:video-archiving-ffmpeg'
```

## 🔄 CI/CD Pipeline

### GitHub Actions Configuration

The system includes a GitHub Actions workflow for automated deployment:

```yaml
# .github/workflows/deploy.yml
name: Deploy Video Archiving System

on:
  push:
    branches: [main]
  pull_request:
    branches: [main]

jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3
      - name: Set up Python
        uses: actions/setup-python@v4
        with:
          python-version: '3.9'
      - name: Install dependencies
        run: |
          pip install -r requirements.txt
          pip install -r requirements-dev.txt
      - name: Run tests
        run: python tests/run_tests.py --type all --coverage
      - name: Upload coverage
        uses: codecov/codecov-action@v3

  deploy-staging:
    needs: test
    runs-on: ubuntu-latest
    if: github.ref == 'refs/heads/develop'
    steps:
      - uses: actions/checkout@v3
      - name: Configure AWS credentials
        uses: aws-actions/configure-aws-credentials@v1
        with:
          aws-access-key-id: ${{ secrets.AWS_ACCESS_KEY_ID }}
          aws-secret-access-key: ${{ secrets.AWS_SECRET_ACCESS_KEY }}
          aws-region: us-east-1
      - name: Deploy to staging
        run: ./deploy.sh staging

  deploy-production:
    needs: test
    runs-on: ubuntu-latest
    if: github.ref == 'refs/heads/main'
    steps:
      - uses: actions/checkout@v3
      - name: Configure AWS credentials
        uses: aws-actions/configure-aws-credentials@v1
        with:
          aws-access-key-id: ${{ secrets.AWS_ACCESS_KEY_ID }}
          aws-secret-access-key: ${{ secrets.AWS_SECRET_ACCESS_KEY }}
          aws-region: us-east-1
      - name: Deploy to production
        run: ./deploy.sh prod
```

### Pipeline Variables

Configure these in GitHub repository settings:

- `AWS_ACCESS_KEY_ID`: AWS access key ID
- `AWS_SECRET_ACCESS_KEY`: AWS secret access key
- `GITHUB_TOKEN`: For deployment authentication (if needed)

## 🔍 Monitoring and Logging

### CloudWatch Dashboards

The system automatically creates CloudWatch dashboards:

```bash
# View dashboards
aws cloudwatch list-dashboards --output json

# Get specific dashboard
aws cloudformation describe-stacks \
  --stack-name VideoArchivingProdStack \
  --query 'Stacks[0].Outputs[?OutputKey==`CloudWatchDashboardUrl`].OutputValue'
```

### Log Groups

Lambda functions create structured log groups:

- `/aws/lambda/video-stream-detection-prod`
- `/aws/lambda/video-ingestion-prod`
- `/aws/lambda/metadata-processing-prod`

### Metrics

Custom metrics published to CloudWatch:

- `StreamDetection` - Count and duration
- `VideoIngestionSize` - Video file sizes
- `VideoIngestionDuration` - Processing time
- `MetadataProcessingTime` - Metadata extraction time

### Alarms

Automated alarms for:

- Lambda function errors (> 5% error rate)
- Lambda function duration (> 80% timeout)
- DynamoDB throttling
- S3 upload failures
- API rate limit exceeded

## 🧪 Testing

### Environment-Specific Testing

```bash
# Development environment tests
ENVIRONMENT=development python tests/run_tests.py --type all

# Staging environment tests
ENVIRONMENT=staging python tests/run_tests.py --type integration

# Production environment tests (read-only)
ENVIRONMENT=production python tests/run_tests.py --type unit
```

### Load Testing

```bash
# Install load testing tools
pip install locust

# Run load test against stream detection
locust -f tests/load_test/stream_detection.py --host https://api.dev.example.com --users 100

# Run load test against video ingestion
locust -f tests/load_test/video_ingestion.py --host https://api.dev.example.com --users 50
```

## 🔐 Security

### SSL/TLS Configuration

All endpoints use HTTPS with valid certificates:

```bash
# Verify SSL certificate
openssl s_client -connect api.example.com:443 -servername api.example.com < /dev/null
```

### IAM Role Least Privilege

Lambda functions use minimal required permissions:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": [
        "logs:CreateLogGroup",
        "logs:CreateLogStream",
        "logs:PutLogEvents"
      ],
      "Resource": "arn:aws:logs:*:*:*"
    },
    {
      "Effect": "Allow",
      "Action": [
        "s3:GetObject",
        "s3:PutObject",
        "s3:DeleteObject"
      ],
      "Resource": "arn:aws:s3:::video-archive-bucket/*"
    }
  ]
}
```

### KMS Encryption

All S3 buckets use KMS encryption:

```bash
# Create KMS key
aws kms create-key \
  --description "Video archiving encryption key" \
  --key-usage ENCRYPT_DECRYPT \
  --origin AWS_KMS

# Configure bucket with KMS
aws s3api put-bucket-encryption \
  --bucket video-archive-prod \
  --server-side-encryption-configuration '{"Rules":[{"ApplyServerSideEncryptionByDefault":{"SSEAlgorithm":"aws:kms","KMSMasterKeyID":"arn:aws:kms:us-east-1:123456789012:key/12345678-1234-5678-9012"}}]}'
```

## 🚨 Rollback

### Manual Rollback

```bash
# Rollback to previous version
cdk deploy VideoArchivingMainStack \
  --require-approval never \
  --parameters PreviousDeploymentId=previous-deployment-id

# Rollback specific stack
cdk deploy VideoArchivingMainStack \
  --require-approval never \
  --rollback true
```

### Automated Rollback

The system includes automatic rollback on failure:

- CloudFormation rollback protection enabled
- Health checks after deployment
- Automatic traffic shifting on failure

## 📊 Performance Tuning

### Lambda Optimization

```bash
# Configure memory based on usage
aws lambda update-function-configuration \
  --function-name video-stream-detection-prod \
  --memory-size 1024 \
  --timeout 300

# Configure provisioned concurrency
aws lambda put-function-concurrency \
  --function-name video-stream-detection-prod \
  --reserved-concurrent-executions 10
```

### DynamoDB Optimization

```bash
# Configure auto-scaling
aws dynamodb update-table \
  --table-name video-archiving-prod \
  --billing-mode PAY_PER_REQUEST

# Configure DAX for read performance
aws dax create-cluster \
  --cluster-name video-archiving-dax \
  --iam-role-arn arn:aws:iam::123456789012:role/DAXRole \
  --node-type dax.r4.large \
  --replication-factor 3
```

### S3 Optimization

```bash
# Configure lifecycle policies
aws s3api put-bucket-lifecycle-configuration \
  --bucket video-archive-prod \
  --lifecycle-configuration-rules '{
    "Rules": [
      {
        "ID": "IntelligentTiering",
        "Status": "Enabled",
        "Transitions": [
          {
            "Days": 30,
            "StorageClass": "GLACIER"
          },
          {
            "Days": 90,
            "StorageClass": "DEEP_ARCHIVE"
          }
        ]
      }
    ]
  }'

# Configure cross-region replication
aws s3api put-bucket-replication \
  --bucket video-archive-prod \
  --replication-configuration '{
    "Role": "arn:aws:iam::123456789012:role/S3ReplicationRole",
    "Rules": [
      {
        "ID": "BackupRule",
        "Status": "Enabled",
        "Prefix": "",
        "Destination": {
          "Bucket": "video-archive-backup",
          "StorageClass": "STANDARD"
        }
      }
    ]
  }'
```

## 🔧 Troubleshooting

### Common Deployment Issues

1. **CDK Bootstrap Error**
   ```bash
   # Solution: Bootstrap CDK first
   cdk bootstrap aws://ACCOUNT-ID/REGION
   ```

2. **IAM Permission Denied**
   ```bash
   # Solution: Check IAM permissions
   aws iam simulate-principal-policy \
     --policy-source-arn arn:aws:iam::123456789012:role/VideoArchivingRole \
     --action-names s3:GetObject \
     --resource-arns arn:aws:s3:::video-archive-prod/*
   ```

3. **Lambda Timeout**
   ```bash
   # Solution: Increase timeout or optimize code
   aws lambda update-function-configuration \
     --function-name video-stream-detection-prod \
     --timeout 600
   ```

4. **DynamoDB Throttling**
   ```bash
   # Solution: Check consumed capacity
   aws dynamodb describe-table \
     --table-name video-archiving-prod \
     --query 'Table.ConsumedCapacity'
   ```

### Debug Commands

```bash
# Check CloudFormation events
aws cloudformation describe-stack-events \
  --stack-name VideoArchivingProdStack \
  --max-items 50

# Check Lambda logs in real-time
aws logs tail /aws/lambda/video-stream-detection-prod --follow --since 1h

# Check EventBridge delivery
aws events put-events \
  --entries '[{"Source": "com.aws.events","DetailType": "Scheduled Event"}]' \
  --entry 'video-archiving-test'

# Test Lambda function locally
sam local invoke video-stream-detection \
  --event file://test-event.json \
  --parameter-values ParameterKey=ParameterValue
```

## 📋 Maintenance

### Regular Maintenance Tasks

1. **Weekly**: Review CloudWatch metrics and logs
2. **Monthly**: Update Lambda layers and dependencies
3. **Quarterly**: Review and rotate API credentials
4. **Annually**: Security audit and compliance review

### Backup Strategy

```bash
# Export CloudFormation template
cdk synth --all --output template.yaml

# Backup S3 data
aws s3 sync s3://video-archive-prod/ s3://video-archive-backup-prod/ --delete

# Backup DynamoDB data
aws dynamodb create-backup \
  --table-name video-archiving-prod \
  --s3-bucket video-archive-backup-prod \
  --s3-prefix dynamodb-backup/
```

### Disaster Recovery

```bash
# Deploy to backup region
./deploy.sh prod --region us-west-2

# Update DNS to point to backup region
# Monitor failover and failback procedures
```

This deployment guide covers all aspects of deploying and maintaining the video stream archiving system in production.