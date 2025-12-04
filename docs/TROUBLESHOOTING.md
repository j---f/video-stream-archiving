# Troubleshooting Guide

This guide provides solutions to common issues encountered with the video stream archiving system.

## 🚨 Quick Diagnostics

### Health Check Status

First, check the overall system health:

```bash
# Check all Lambda functions
for function in video-stream-detection video-ingestion metadata-processing; do
  echo "=== $function Health Check ==="
  aws lambda invoke \
    --function-name ${function}-prod \
    --payload '{"health_check": true}' \
    --cli-read-timeout 30
done

# Check EventBridge rules
aws events list-rules --name-prefix video-archiving

# Check S3 buckets
for bucket in video-archive-prod thumbnail-archive-prod; do
  echo "=== $bucket Status ==="
  aws s3api get-bucket-location --bucket $bucket
done

# Check DynamoDB table
aws dynamodb describe-table --table-name video-archiving-prod
```

### Log Analysis

Check recent logs for errors:

```bash
# Stream Detection logs (last hour)
aws logs filter-log-events \
  --log-group-name /aws/lambda/video-stream-detection-prod \
  --start-time $(date -u -d '1 hour ago' +%Y-%m-%dT%H:%M:%SZ) \
  --filter-pattern 'ERROR'

# Video Ingestion logs (last hour)
aws logs filter-log-events \
  --log-group-name /aws/lambda/video-ingestion-prod \
  --start-time $(date -u -d '1 hour ago' +%Y-%m-%dT%H:%M:%SZ) \
  --filter-pattern 'ERROR'

# Metadata Processing logs (last hour)
aws logs filter-log-events \
  --log-group-name /aws/lambda/metadata-processing-prod \
  --start-time $(date -u -d '1 hour ago' +%Y-%m-%dT%H:%M:%SZ) \
  --filter-pattern 'ERROR'
```

## 🔧 Common Issues

### 1. Deployment Failures

#### CDK Bootstrap Required

**Error**: `Need to bootstrap AWS CDK`

**Solution**:
```bash
cdk bootstrap aws://ACCOUNT-ID/REGION
```

**Verification**:
```bash
cdk bootstrap --show
```

#### IAM Permission Errors

**Error**: `AccessDenied: User is not authorized to perform: action`

**Solution**:
```bash
# Check current user
aws sts get-caller-identity

# Verify required permissions
aws iam simulate-principal-policy \
  --policy-source-arn arn:aws:iam::ACCOUNT-ID:role/VideoArchivingRole \
  --action-names "cloudformation:* lambda:* s3:* dynamodb:* events:*" \
  --resource-arns "*"
```

#### Stack Creation Timeout

**Error**: `CREATE_FAILED: Template error: instance profile arn:aws:lambda::vpc:xxxx:security-group/xxxx does not exist`

**Solution**:
```bash
# Check VPC and security group existence
aws ec2 describe-security-groups --group-ids sg-xxxx
aws ec2 describe-vpcs --vpc-ids vpc-xxxx

# Update CDK configuration with correct VPC IDs
```

### 2. Lambda Function Issues

#### Timeout Errors

**Symptoms**:
- Functions timing out after 30 seconds
- Incomplete video recordings
- Partial metadata processing

**Solutions**:

1. **Increase Timeout**:
```bash
aws lambda update-function-configuration \
  --function-name video-stream-detection-prod \
  --timeout 300
```

2. **Optimize Code**:
```python
# Add progress logging
logger.info("Processing step 1 completed", step=1, total_steps=5)

# Use async operations efficiently
import asyncio
await asyncio.gather(*tasks)
```

3. **Check Resource Limits**:
```bash
# Check concurrent execution limits
aws lambda get-function-configuration \
  --function-name video-stream-detection-prod \
  --query 'Concurrency.{ReservedConcurrentExecutions,MaxConcurrentExecutions}'
```

#### Memory Issues

**Symptoms**:
- Out of memory errors
- Functions crashing unexpectedly
- Slow performance

**Solutions**:

1. **Increase Memory**:
```bash
aws lambda update-function-configuration \
  --function-name video-stream-detection-prod \
  --memory-size 1024
```

2. **Monitor Memory Usage**:
```bash
# Check memory usage in logs
aws logs filter-log-events \
  --log-group-name /aws/lambda/video-stream-detection-prod \
  --filter-pattern 'REPORT RequestId' \
  --start-time $(date -u -d '10 minutes ago' +%Y-%m-%dT%H:%M:%SZ)
```

#### Cold Start Issues

**Symptoms**:
- First invocation takes > 5 seconds
- Inconsistent performance
- High latency on infrequent functions

**Solutions**:

1. **Enable Provisioned Concurrency**:
```bash
aws lambda put-function-concurrency \
  --function-name video-stream-detection-prod \
  --reserved-concurrent-executions 5
```

2. **Configure Warmer**:
```python
# Add scheduled warmer
def lambda_handler(event, context):
    if event.get('source') == 'aws.events':
        # Regular processing
        return main_handler(event, context)
    else:
        # Warmer invocation
        return {'statusCode': 200}
```

### 3. Platform Adapter Issues

#### YouTube API Errors

**Error**: `quotaExceeded: The request cannot be completed because you have exceeded your quota`

**Solution**:
```python
# Implement exponential backoff
import time
import random

def make_youtube_request():
    for attempt in range(5):
        try:
            return youtube_api_call()
        except QuotaExceededError:
            if attempt < 4:
                wait_time = (2 ** attempt) + random.uniform(0, 1)
                time.sleep(wait_time)
            else:
                raise
```

**Verification**:
```bash
# Check quota usage
aws ssm get-parameter \
  --name "/video-archiving/prod/platforms/youtube/quota_used" \
  --with-decryption
```

#### Twitch API Errors

**Error**: `Authentication failed: Invalid OAuth token`

**Solution**:
```python
# Refresh access token
async def refresh_twitch_token(adapter):
    try:
        await adapter._get_access_token()
    except AuthenticationError:
        logger.error("Twitch token refresh failed")
        raise
```

#### Facebook API Errors

**Error**: `OAuthException: Invalid access token`

**Solution**:
```bash
# Update access token in SSM
aws ssm put-parameter \
  --name "/video-archiving/prod/platforms/facebook/access_token" \
  --value "new-access-token" \
  --type SecureString \
  --overwrite
```

### 4. S3 Storage Issues

#### Upload Failures

**Symptoms**:
- Incomplete uploads
- Corrupted files
- Upload timeouts

**Solutions**:

1. **Check Multipart Upload**:
```python
# Verify multipart upload completion
try:
    result = await s3_manager.upload_file(file_path, s3_key)
    assert result.size == os.path.getsize(file_path)
except Exception as e:
    logger.error(f"Upload failed: {e}")
    # Retry with smaller part size
    await s3_manager.upload_file(file_path, s3_key, part_size=5*1024*1024)
```

2. **Check S3 Permissions**:
```bash
# Verify Lambda function permissions
aws lambda get-policy \
  --function-name video-ingestion-prod

# Check bucket policies
aws s3api get-bucket-policy --bucket video-archive-prod
```

#### Storage Class Issues

**Error**: `InvalidStorageClass: The storage class you specified is not valid`

**Solution**:
```bash
# Update storage class in configuration
aws ssm put-parameter \
  --name "/video-archiving/prod/storage/storage_class" \
  --value "INTELLIGENT_TIERING" \
  --type String
```

### 5. DynamoDB Issues

#### Throttling Errors

**Error**: `ProvisionedThroughputExceededException`

**Solutions**:

1. **Enable On-Demand Capacity**:
```bash
aws dynamodb update-table \
  --table-name video-archiving-prod \
  --billing-mode PAY_PER_REQUEST
```

2. **Implement Exponential Backoff**:
```python
import time
from botocore.exceptions import ClientError

def dynamodb_operation_with_retry(operation, *args, **kwargs):
    for attempt in range(5):
        try:
            return operation(*args, **kwargs)
        except ClientError as e:
            if e.response['Error']['Code'] == 'ProvisionedThroughputExceededException':
                if attempt < 4:
                    wait_time = (2 ** attempt) * 0.1
                    time.sleep(wait_time)
                else:
                    raise
            else:
                raise
```

#### Hot Partition Issues

**Symptoms**:
- Uneven distribution of read/write capacity
- Hot keys causing throttling

**Solutions**:

1. **Use Global Secondary Indexes**:
```python
# Query using GSI instead of hot keys
response = dynamodb_client.query(
    TableName='video-archiving-prod',
    IndexName='GSI1',  # Platform index
    KeyConditionExpression='platform = :platform',
    ExpressionAttributeValues={':platform': {'S': 'youtube'}}
)
```

2. **Distribute Access Patterns**:
```python
# Use different write patterns
def write_stream_record(record):
    # Write to different partition key
    return dynamodb_client.put_item(
        TableName='video-archiving-prod',
        Item={
            'PK': f"PLATFORM#{record.platform}",
            'SK': f"STREAM#{record.stream_id}",
            'GSI1PK': f"PLATFORM#{record.platform}",
            'GSI1SK': record.start_time.isoformat(),
            ...
        }
    )
```

### 6. EventBridge Issues

#### Event Delivery Failures

**Error**: `No rule was found matching the provided ID`

**Solutions**:

1. **Check EventBridge Rules**:
```bash
aws events list-rules --name-prefix video-archiving
```

2. **Verify Event Pattern**:
```bash
aws events test-event-pattern \
  --event-pattern '{"source": ["video.archiving.system"]}'
```

#### Dead Letter Queue Issues

**Error**: `Lambda execution failed: DeadLetterQueue`

**Solutions**:

1. **Check DLQ Messages**:
```bash
aws sqs receive-message \
  --queue-url video-archiving-dlq \
  --max-number-of-messages 10 \
  --wait-time-seconds 1
```

2. **Monitor DLQ Size**:
```bash
aws sqs get-queue-attributes \
  --queue-url video-archiving-dlq \
  --attribute-names All
```

## 🔍 Debugging Tools

### Local Debugging

```bash
# Run Lambda locally with SAM CLI
sam local invoke video-stream-detection \
  --event-file test-event.json \
  --debug-port 5858

# Test with environment variables
sam local invoke video-stream-detection \
  --env-vars ENVIRONMENT=development \
  --env-vars DEBUG=true
```

### Remote Debugging

```bash
# Enable X-Ray tracing
aws lambda update-function-configuration \
  --function-name video-stream-detection-prod \
  --tracing-config Mode=Active

# Check X-Ray traces
aws xray get-trace-summaries \
  --time-range-type LastHour
```

### Performance Monitoring

```bash
# Monitor Lambda duration
aws logs filter-log-events \
  --log-group-name /aws/lambda/video-stream-detection-prod \
  --filter-pattern 'REPORT RequestId' \
  --start-time $(date -u -d '1 hour ago' +%Y-%m-%dT%H:%M:%SZ) | \
  jq '.logEvents[].message | fromjson | .duration_ms'
```

## 📊 Performance Optimization

### Lambda Optimization

1. **Memory and CPU Allocation**:
```bash
# Monitor usage
aws lambda get-function-metrics-configuration \
  --function-name video-stream-detection-prod \
  --metric-name Duration \
  --period 300 \
  --statistics Average

# Optimize based on metrics
aws lambda update-function-configuration \
  --function-name video-stream-detection-prod \
  --memory-size 1024 \
  --timeout 300
```

2. **Cold Start Reduction**:
```python
# Implement keep-alive pattern
def lambda_handler(event, context):
    if event.get('keep_alive'):
        return {'statusCode': 200}
    
    # Main processing
    return main_handler(event, context)
```

### Database Optimization

1. **Query Optimization**:
```python
# Use projection to reduce data transfer
response = dynamodb_client.query(
    TableName='video-archiving-prod',
    ProjectionExpression='platform, channel_id, stream_id, status, start_time',
    KeyConditionExpression='platform = :platform',
    ExpressionAttributeValues={':platform': {'S': 'youtube'}}
)
```

2. **Batch Operations**:
```python
# Use batch write for multiple items
with dynamodb_table.batch_writer() as batch:
    for item in items:
        batch.put_item(Item=item)
```

## 🚨 Emergency Procedures

### System Recovery

1. **Scale Down During Issues**:
```bash
# Reduce concurrency
aws lambda put-function-concurrency \
  --function-name video-stream-detection-prod \
  --reserved-concurrent-executions 1

# Disable problematic functions
aws lambda update-function-configuration \
  --function-name video-ingestion-prod \
  --runtime nodejs18.x \
  --handler index.disabled
```

2. **Manual Recovery**:
```bash
# Re-deploy last known good version
cdk deploy VideoArchivingMainStack \
  --parameters PreviousDeploymentId=known-good-deployment-id

# Clear stuck queues
aws sqs purge-queue --queue-url video-archiving-dlq
```

### Data Recovery

1. **S3 Data Recovery**:
```bash
# Check for incomplete uploads
aws s3api list-multipart-uploads \
  --bucket video-archive-prod

# Abort incomplete uploads
aws s3api abort-multipart-upload \
  --bucket video-archive-prod \
  --key incomplete-upload-id
```

2. **DynamoDB Data Recovery**:
```bash
# Enable point-in-time recovery
aws dynamodb enable-point-in-time-recovery \
  --table-name video-archiving-prod \
  --point-in-time-recovery-specification PointInTimeRecoverySpecification={
    "PointInTimeRecoveryOptimal": true
  }
```

## 📞 Getting Help

### Support Channels

1. **Create Support Request**:
   - Collect logs and metrics
   - Document reproduction steps
   - Include system information
   - Create GitHub issue with template

2. **Escalation Path**:
   - Level 1: GitHub Issues
   - Level 2: Email support@company.com
   - Level 3: Emergency hotline

3. **Information to Collect**:
   ```bash
   # System information
   uname -a
   python --version
   aws --version
   
   # AWS configuration
   aws configure list
   
   # Lambda configuration
   aws lambda get-function --function-name video-stream-detection-prod
   aws lambda get-function --function-name video-ingestion-prod
   aws lambda get-function --function-name metadata-processing-prod
   
   # Recent logs
   aws logs tail /aws/lambda/video-stream-detection-prod --since 1h
   aws logs tail /aws/lambda/video-ingestion-prod --since 1h
   aws logs tail /aws/lambda/metadata-processing-prod --since 1h
   ```

### Community Resources

- **GitHub Issues**: [repository/issues](https://github.com/your-org/video-stream-archiving/issues)
- **Documentation**: [docs/](https://github.com/your-org/video-stream-archiving/docs)
- **Discord/Slack**: Community support channels
- **Stack Overflow**: Tag questions with `video-stream-archiving`

---

This troubleshooting guide should help resolve most common issues with the video stream archiving system. For issues not covered here, please create a GitHub issue with detailed logs and reproduction steps.