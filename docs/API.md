# API Documentation

This document provides detailed API documentation for the video stream archiving system Lambda functions.

## Stream Detection Lambda

### Handler Function

```python
def lambda_handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]
```

#### Input Event

**Scheduled Event (CloudWatch Events)**
```json
{
  "source": "aws.events",
  "detail-type": "Scheduled Event",
  "detail": {},
  "resources": [
    "arn:aws:events:us-east-1:123456789012:rule/VideoStreamDetectionSchedule"
  ]
}
```

**Manual Invocation**
```json
{
  "channels": ["channel1", "channel2"],
  "platforms": ["youtube", "twitch"]
}
```

#### Output Response

**Success Response**
```json
{
  "statusCode": 200,
  "body": {
    "total_channels": 10,
    "live_streams_detected": 2,
    "errors": 0,
    "detection_time": "2023-01-01T12:00:00Z"
  },
  "headers": {
    "Content-Type": "application/json"
  }
}
```

**Error Response**
```json
{
  "statusCode": 500,
  "body": {
    "error": "Stream detection failed",
    "message": "API rate limit exceeded"
  },
  "headers": {
    "Content-Type": "application/json"
  }
}
```

### Health Check

```bash
curl -X POST "https://endpoint.dev/health" -d '{"health_check": true}'
```

**Health Check Response**
```json
{
  "status": "healthy",
  "timestamp": "2023-01-01T12:00:00Z",
  "configuration_errors": [],
  "adapter_status": {
    "youtube": {
      "status": "healthy",
      "rate_limited": false,
      "rate_limit_info": {
        "platform": "youtube",
        "requests_today": 50,
        "quota_per_day": 10000,
        "quota_remaining_today": 9950
      }
    }
  },
  "enabled_channels_count": 10
}
```

## Video Ingestion Lambda

### Handler Function

```python
def lambda_handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]
```

#### Input Event

**Stream Detected Event (EventBridge)**
```json
{
  "source": "video.archiving.system",
  "detail-type": "stream.detected",
  "detail": {
    "platform": "youtube",
    "channel_id": "UCxxxxxxxxxxxxxxxxxxxxx",
    "channel_name": "Example Channel",
    "stream_id": "xxxxxxxxxxx",
    "stream_title": "Live Stream Title",
    "stream_description": "Stream description",
    "stream_url": "https://www.youtube.com/watch?v=xxxxxxxxxxx",
    "thumbnail_url": "https://example.com/thumbnail.jpg",
    "viewer_count": 150,
    "language": "en",
    "tags": ["gaming", "live"],
    "category": "Gaming",
    "detection_time": "2023-01-01T12:00:00Z"
  }
}
```

#### Output Response

**Success Response**
```json
{
  "statusCode": 200,
  "body": {
    "status": "success",
    "message": "Stream recording completed",
    "s3_key": "videos/youtube/UCxxxxxxxx/2023/01/01/xxxxxxxxxxx.mp4"
  },
  "headers": {
    "Content-Type": "application/json"
  }
}
```

**Error Response**
```json
{
  "statusCode": 500,
  "body": {
    "status": "error",
    "message": "Stream recording failed",
    "error": "FFmpeg process timeout"
  },
  "headers": {
    "Content-Type": "application/json"
  }
}
```

### Health Check

```bash
curl -X POST "https://endpoint.dev/health" -d '{"health_check": true}'
```

**Health Check Response**
```json
{
  "status": "healthy",
  "timestamp": "2023-01-01T12:00:00Z",
  "configuration_errors": [],
  "ffmpeg_available": true,
  "temp_dir_accessible": true,
  "adapter_status": {
    "youtube": {
      "status": "healthy",
      "rate_limited": false
    }
  },
  "s3_accessible": true
}
```

## Metadata Processing Lambda

### Handler Function

```python
def lambda_handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]
```

#### Input Event

**Video Ingestion Completed Event (EventBridge)**
```json
{
  "source": "video.archiving.system",
  "detail-type": "video.ingestion.completed",
  "detail": {
    "platform": "youtube",
    "channel_id": "UCxxxxxxxxxxxxxxxxxxxxx",
    "stream_id": "xxxxxxxxxxx",
    "video_s3_key": "videos/youtube/UCxxxxxxxx/2023/01/01/xxxxxxxxxxx.mp4",
    "video_s3_bucket": "video-archive-bucket",
    "file_size_bytes": 1048576,
    "duration_seconds": 1800,
    "resolution_width": 1920,
    "resolution_height": 1080,
    "video_codec": "h264",
    "audio_codec": "aac",
    "format": "mp4",
    "ingestion_start_time": "2023-01-01T12:00:00Z",
    "ingestion_end_time": "2023-01-01T12:30:00Z"
  }
}
```

#### Output Response

**Success Response**
```json
{
  "statusCode": 200,
  "body": {
    "status": "success",
    "message": "Video metadata processing completed",
    "metadata": {
      "platform": "youtube",
      "channel_id": "UCxxxxxxxx",
      "stream_id": "xxxxxxxxxxx",
      "video_s3_key": "videos/youtube/UCxxxxxxxx/2023/01/01/xxxxxxxxxxx.mp4",
      "duration_seconds": 1800,
      "resolution_width": 1920,
      "resolution_height": 1080,
      "video_codec": "h264",
      "audio_codec": "aac",
      "format": "mp4",
      "thumbnail_count": 3
    }
  },
  "headers": {
    "Content-Type": "application/json"
  }
}
```

**Error Response**
```json
{
  "statusCode": 500,
  "body": {
    "status": "error",
    "message": "Metadata processing failed",
    "error": "FFprobe process failed"
  },
  "headers": {
    "Content-Type": "application/json"
  }
}
```

### Health Check

```bash
curl -X POST "https://endpoint.dev/health" -d '{"health_check": true}'
```

**Health Check Response**
```json
{
  "status": "healthy",
  "timestamp": "2023-01-01T12:00:00Z",
  "configuration_errors": [],
  "ffmpeg_available": true,
  "ffprobe_available": true,
  "temp_dir_accessible": true,
  "s3_accessible": true
}
```

## Error Codes

| Status Code | Description | Resolution |
|-------------|-------------|------------|
| 200 | Success | - |
| 400 | Bad Request | Check input format |
| 401 | Unauthorized | Check credentials |
| 403 | Forbidden | Check permissions |
| 429 | Rate Limited | Wait and retry |
| 500 | Internal Error | Check logs |

## Rate Limits

### YouTube API
- **Daily Quota**: 10,000 units
- **Per Minute**: 300 units
- **Per Channel**: 100 requests per minute

### Twitch API
- **Per Minute**: 800 requests
- **Per Hour**: No hard limit (within reason)

### Facebook API
- **Per Hour**: 200 requests
- **Per Day**: 4,800 requests

### Instagram API
- **Per Hour**: 200 requests
- **Per Day**: 4,800 requests

## Event Types

### Stream Detection Events

```json
{
  "source": "video.archiving.system",
  "detail-type": "stream.detected",
  "detail": {
    "platform": "youtube|twitch|facebook|instagram",
    "channel_id": "string",
    "channel_name": "string",
    "stream_id": "string",
    "stream_title": "string",
    "stream_description": "string",
    "stream_url": "string",
    "thumbnail_url": "string",
    "viewer_count": "number",
    "language": "string",
    "tags": ["string"],
    "category": "string",
    "detection_time": "ISO8601 timestamp"
  }
}
```

```json
{
  "source": "video.archiving.system",
  "detail-type": "stream.started",
  "detail": {
    "platform": "string",
    "channel_id": "string",
    "stream_id": "string",
    "start_time": "ISO8601 timestamp"
  }
}
```

```json
{
  "source": "video.archiving.system",
  "detail-type": "stream.ended",
  "detail": {
    "platform": "string",
    "channel_id": "string",
    "stream_id": "string",
    "end_time": "ISO8601 timestamp"
  }
}
```

### Video Processing Events

```json
{
  "source": "video.archiving.system",
  "detail-type": "video.ingestion.started",
  "detail": {
    "platform": "string",
    "channel_id": "string",
    "stream_id": "string",
    "video_s3_key": "string",
    "start_time": "ISO8601 timestamp"
  }
}
```

```json
{
  "source": "video.archiving.system",
  "detail-type": "video.ingestion.completed",
  "detail": {
    "platform": "string",
    "channel_id": "string",
    "stream_id": "string",
    "video_s3_key": "string",
    "video_s3_bucket": "string",
    "file_size_bytes": "number",
    "duration_seconds": "number",
    "resolution_width": "number",
    "resolution_height": "number",
    "video_codec": "string",
    "audio_codec": "string",
    "format": "string",
    "ingestion_start_time": "ISO8601 timestamp",
    "ingestion_end_time": "ISO8601 timestamp"
  }
}
```

```json
{
  "source": "video.archiving.system",
  "detail-type": "video.ingestion.failed",
  "detail": {
    "platform": "string",
    "channel_id": "string",
    "stream_id": "string",
    "error": "string",
    "error_time": "ISO8601 timestamp"
  }
}
```

```json
{
  "source": "video.archiving.system",
  "detail-type": "metadata.processing.started",
  "detail": {
    "platform": "string",
    "channel_id": "string",
    "stream_id": "string",
    "video_s3_key": "string",
    "start_time": "ISO8601 timestamp"
  }
}
```

```json
{
  "source": "video.archiving.system",
  "detail-type": "metadata.processing.completed",
  "detail": {
    "platform": "string",
    "channel_id": "string",
    "stream_id": "string",
    "video_s3_key": "string",
    "duration_seconds": "number",
    "resolution_width": "number",
    "resolution_height": "number",
    "video_codec": "string",
    "audio_codec": "string",
    "format": "string",
    "thumbnail_count": "number",
    "processing_start_time": "ISO8601 timestamp",
    "processing_end_time": "ISO8601 timestamp"
  }
}
```

```json
{
  "source": "video.archiving.system",
  "detail-type": "metadata.processing.failed",
  "detail": {
    "platform": "string",
    "channel_id": "string",
    "stream_id": "string",
    "video_s3_key": "string",
    "error": "string",
    "error_time": "ISO8601 timestamp"
  }
}
```

```json
{
  "source": "video.archiving.system",
  "detail-type": "thumbnail.generated",
  "detail": {
    "platform": "string",
    "channel_id": "string",
    "stream_id": "string",
    "thumbnail_s3_key": "string",
    "thumbnail_count": "number",
    "generation_time": "ISO8601 timestamp"
  }
}
```

## SDK Examples

### Python SDK

```python
import boto3
import json

# Invoke Stream Detection Lambda
lambda_client = boto3.client('lambda')

response = lambda_client.invoke(
    FunctionName='video-stream-detection-prod',
    InvocationType='Event',
    Payload=json.dumps({
        'channels': ['UCxxxxxxxx'],
        'platforms': ['youtube']
    })
)

result = json.loads(response['Payload'].read())
print(result)
```

### JavaScript SDK

```javascript
const AWS = require('aws-sdk');

const lambda = new AWS.Lambda();

const params = {
  FunctionName: 'video-stream-detection-prod',
  InvocationType: 'Event',
  Payload: JSON.stringify({
    channels: ['UCxxxxxxxx'],
    platforms: ['youtube']
  })
};

lambda.invoke(params, (err, data) => {
  if (err) {
    console.error('Error:', err);
    return;
  }
  
  const result = JSON.parse(data.Payload);
  console.log('Result:', result);
});
```

## CLI Tools

### AWS CLI

```bash
# Invoke Stream Detection Lambda
aws lambda invoke \
  --function-name video-stream-detection-prod \
  --invocation-type Event \
  --payload '{"channels": ["UCxxxxxxxx"], "platforms": ["youtube"]}' \
  --cli-read-timeout 30

# Get Lambda logs
aws logs tail /aws/lambda/video-stream-detection-prod --follow

# Check EventBridge rules
aws events list-rules --name-prefix video-archiving
```

## Authentication

All Lambda functions use AWS IAM roles for authentication. Ensure the execution role has:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": [
        "logs:CreateLogGroup",
        "logs:CreateLogStream",
        "logs:PutLogEvents",
        "events:PutEvents",
        "s3:GetObject",
        "s3:PutObject",
        "s3:DeleteObject",
        "s3:ListBucket",
        "dynamodb:GetItem",
        "dynamodb:PutItem",
        "dynamodb:UpdateItem",
        "dynamodb:Query",
        "dynamodb:Scan",
        "ssm:GetParameter",
        "ssm:GetParametersByPath",
        "secretsmanager:GetSecretValue"
      ],
      "Resource": "*"
    }
  ]
}