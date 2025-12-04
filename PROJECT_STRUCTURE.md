# Video Stream Archiving CDK Project Structure

This document outlines the complete project structure for the AWS CDK video stream archiving system.

## Directory Structure

```
video-stream-archiving/
├── app.py                          # Main CDK application entry point
├── cdk.json                         # CDK configuration and context
├── requirements.txt                   # Production Python dependencies
├── requirements-dev.txt              # Development and testing dependencies
├── deploy.sh                        # Deployment script with environment support
├── README.md                        # Comprehensive project documentation
├── PROJECT_STRUCTURE.md              # This file
├── .github/
│   └── workflows/
│       └── deploy.yml              # GitHub Actions CI/CD pipeline
├── stacks/                          # CDK stack definitions
│   ├── __init__.py
│   ├── video_archiving_main_stack.py    # Main orchestrator stack
│   ├── security_stack.py               # KMS keys and IAM roles
│   ├── storage_stack.py                # S3 buckets and lifecycle policies
│   ├── database_stack.py               # DynamoDB tables and indexes
│   ├── compute_stack.py                # Lambda functions and API Gateway
│   ├── eventbridge_stack.py            # Event rules and schedules
│   ├── monitoring_stack.py             # CloudWatch alarms and dashboards
│   └── configuration_stack.py         # Parameter Store and Secrets Manager
├── lambda/                          # Lambda function code (infrastructure only)
│   ├── stream_detection/
│   ├── video_ingestion/
│   ├── metadata_extraction/
│   ├── video_transcoding/
│   ├── storage_tiering/
│   ├── error_handling/
│   └── webhook_processing/
├── layers/                          # Lambda layers for shared dependencies
│   ├── common/
│   ├── ffmpeg/
│   └── media_processing/
├── tests/                            # Test suites
│   ├── unit/
│   ├── integration/
│   └── smoke_tests.py
└── config/                           # Configuration files and templates
    ├── bucket-structure/
    └── readmes/
```

## Stack Dependencies

The stacks are deployed in the following order to handle dependencies:

1. **SecurityStack** (foundational)
   - Provides KMS keys for encryption
   - Creates IAM roles for all Lambda functions
   - No dependencies

2. **StorageStack** (depends on SecurityStack)
   - Uses KMS keys from SecurityStack for encryption
   - Creates S3 buckets with lifecycle policies

3. **DatabaseStack** (depends on SecurityStack)
   - Uses KMS keys from SecurityStack for encryption
   - Creates DynamoDB tables with streams

4. **ConfigurationStack** (depends on SecurityStack)
   - Uses KMS keys from SecurityStack for secret encryption
   - Creates Parameter Store and Secrets Manager resources

5. **ComputeStack** (depends on SecurityStack, StorageStack, DatabaseStack)
   - Uses IAM roles from SecurityStack
   - Uses S3 buckets from StorageStack
   - Uses DynamoDB tables from DatabaseStack
   - Creates Lambda functions and API Gateway

6. **EventBridgeStack** (depends on ComputeStack)
   - Uses Lambda functions from ComputeStack as targets
   - Creates event rules and schedules

7. **MonitoringStack** (depends on all other stacks)
   - Monitors resources from all other stacks
   - Creates CloudWatch alarms and dashboards

## Key Features

### Security
- KMS encryption for all data at rest
- IAM roles with principle of least privilege
- Resource tagging for cost allocation
- Secure credential management

### Scalability
- Serverless architecture with auto-scaling
- Event-driven processing with SQS queues
- Intelligent storage tiering
- Multi-platform support

### Reliability
- Cross-region replication for disaster recovery
- Dead letter queues for error handling
- Point-in-time recovery for databases
- Comprehensive monitoring and alerting

### Cost Optimization
- Pay-per-use compute model
- Automated storage lifecycle policies
- Resource tagging and monitoring
- Intelligent tiering based on access patterns

## Configuration Management

### Environment-Specific Settings
- Development: Minimal resources, verbose logging
- Staging: Production-like configuration with testing data
- Production: Full resources with optimized settings

### Feature Flags
- Enable/disable functionality without code changes
- A/B testing support
- Gradual rollout capabilities

## Deployment Process

### Local Development
```bash
# Deploy to development
./deploy.sh dev

# Deploy with dry run
./deploy.sh dev --dry-run

# Deploy to specific region
./deploy.sh prod --region us-west-2
```

### CI/CD Pipeline
- Automated testing on pull requests
- Staging deployment on develop branch
- Production deployment on main branch
- Security scanning and validation

## Monitoring and Observability

### Metrics Collected
- Lambda function performance
- S3 storage utilization
- DynamoDB throughput
- API Gateway request metrics
- Custom application metrics

### Alarms Configured
- High error rates
- Performance degradation
- Resource exhaustion
- Security events

### Dashboards Available
- System overview
- Component-specific metrics
- Historical trends
- Cost analysis

## Extensibility

### Adding New Platforms
1. Create platform adapter in `lambda/adapters/`
2. Add configuration parameters
3. Update EventBridge rules
4. Add monitoring metrics

### Adding New Features
1. Update appropriate stack
2. Add Lambda function if needed
3. Configure event routing
4. Add monitoring and alarms

## Best Practices Implemented

### Infrastructure as Code
- All resources defined in CDK
- Version-controlled configuration
- Automated testing and deployment

### Security
- Encryption everywhere
- Minimal IAM permissions
- Regular credential rotation

### Performance
- Intelligent caching
- Efficient resource usage
- Optimized storage classes

### Reliability
- Error handling and retries
- Dead letter queues
- Health checks and monitoring

## Troubleshooting

### Common Issues
1. **Bootstrap Required**: Run `cdk bootstrap` before first deployment
2. **Permission Errors**: Verify IAM credentials and policies
3. **Resource Limits**: Check AWS service quotas
4. **Timeout Errors**: Increase Lambda timeouts or optimize code

### Debug Commands
```bash
# Check stack status
aws cloudformation describe-stacks --stack-name VideoArchivingDevStack

# View Lambda logs
aws logs tail /aws/lambda/video-stream-detection-dev --follow

# Check EventBridge rules
aws events list-rules --name-prefix video-archiving
```

This structure provides a complete, production-ready foundation for the video stream archiving system with proper separation of concerns, comprehensive monitoring, and automated deployment capabilities.