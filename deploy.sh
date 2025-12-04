#!/bin/bash

# Video Stream Archiving CDK Deployment Script
# Usage: ./deploy.sh [environment] [options]

set -e

# Default values
ENVIRONMENT="dev"
REGION="us-east-1"
PROFILE="default"
REQUIRE_APPROVAL="never"
DRY_RUN=false
VERBOSE=false

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Function to print colored output
print_status() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

print_warning() {
    echo -e "${YELLOW}[WARN]${NC} $1"
}

print_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

print_header() {
    echo -e "${BLUE}================================${NC}"
    echo -e "${BLUE}$1${NC}"
    echo -e "${BLUE}================================${NC}"
}

# Function to display usage
usage() {
    echo "Usage: $0 [ENVIRONMENT] [OPTIONS]"
    echo ""
    echo "ENVIRONMENT:"
    echo "  dev         Development environment (default)"
    echo "  staging     Staging environment"
    echo "  prod        Production environment"
    echo ""
    echo "OPTIONS:"
    echo "  -r, --region REGION      AWS region (default: us-east-1)"
    echo "  -p, --profile PROFILE    AWS profile (default: default)"
    echo "  -a, --approve          Require manual approval"
    echo "  -d, --dry-run          Synthesize and diff only"
    echo "  -v, --verbose          Verbose output"
    echo "  -h, --help             Show this help message"
    echo ""
    echo "EXAMPLES:"
    echo "  $0 dev                    Deploy to development"
    echo "  $0 prod -a               Deploy to production with approval"
    echo "  $0 staging -r us-west-2   Deploy to staging in us-west-2"
    echo "  $0 dev -d                 Dry run for development"
}

# Parse command line arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        dev|staging|prod)
            ENVIRONMENT="$1"
            shift
            ;;
        -r|--region)
            REGION="$2"
            shift 2
            ;;
        -p|--profile)
            PROFILE="$2"
            shift 2
            ;;
        -a|--approve)
            REQUIRE_APPROVAL="always"
            shift
            ;;
        -d|--dry-run)
            DRY_RUN=true
            shift
            ;;
        -v|--verbose)
            VERBOSE=true
            shift
            ;;
        -h|--help)
            usage
            exit 0
            ;;
        *)
            print_error "Unknown option: $1"
            usage
            exit 1
            ;;
    esac
done

# Validate environment
if [[ ! "$ENVIRONMENT" =~ ^(dev|staging|prod)$ ]]; then
    print_error "Invalid environment: $ENVIRONMENT"
    usage
    exit 1
fi

# Set stack name based on environment
STACK_NAME="VideoArchiving$(echo "$ENVIRONMENT" | sed 's/\b\w/\u&/g')Stack"

# Set CDK environment variables
export CDK_ENVIRONMENT="$ENVIRONMENT"
export AWS_REGION="$REGION"
export AWS_PROFILE="$PROFILE"

print_header "Video Stream Archiving Deployment"
print_status "Environment: $ENVIRONMENT"
print_status "Region: $REGION"
print_status "Profile: $PROFILE"
print_status "Stack: $STACK_NAME"
print_status "Require Approval: $REQUIRE_APPROVAL"
print_status "Dry Run: $DRY_RUN"

# Check prerequisites
print_status "Checking prerequisites..."

# Check if AWS CLI is installed
if ! command -v aws &> /dev/null; then
    print_error "AWS CLI is not installed"
    exit 1
fi

# Check if CDK is installed
if ! command -v cdk &> /dev/null; then
    print_error "AWS CDK is not installed"
    exit 1
fi

# Check AWS credentials
if ! aws sts get-caller-identity --profile "$PROFILE" &> /dev/null; then
    print_error "AWS credentials are not configured for profile: $PROFILE"
    exit 1
fi

# Check if CDK is bootstrapped
if ! aws cloudformation describe-stacks --stack-name "CDKToolkit" --region "$REGION" --profile "$PROFILE" &> /dev/null; then
    print_warning "CDK is not bootstrapped in region $REGION"
    print_status "Bootstrapping CDK..."
    cdk bootstrap --profile "$PROFILE" --region "$REGION"
fi

print_status "Prerequisites check completed"

# Change to project directory
cd "$(dirname "$0")"

# Install dependencies if needed
if [ ! -d "venv" ]; then
    print_status "Creating Python virtual environment..."
    python3 -m venv venv
fi

print_status "Activating virtual environment..."
source venv/bin/activate

print_status "Installing dependencies..."
pip install -r requirements.txt

# CDK commands
if [ "$VERBOSE" = true ]; then
    CDK_VERBOSE="--verbose"
else
    CDK_VERBOSE=""
fi

# Synthesize CloudFormation template
print_status "Synthesizing CloudFormation template..."
cdk synth $CDK_VERBOSE

# Diff if not dry run
if [ "$DRY_RUN" = false ]; then
    print_status "Showing deployment diff..."
    cdk diff $CDK_VERBOSE
fi

# Deploy or dry run
if [ "$DRY_RUN" = true ]; then
    print_status "Dry run completed. No changes deployed."
else
    print_status "Deploying stack: $STACK_NAME"
    
    # Build CDK command
    CDK_CMD="cdk deploy"
    CDK_CMD="$CDK_CMD --require-approval $REQUIRE_APPROVAL"
    CDK_CMD="$CDK_CMD --parameters EnvironmentName=$ENVIRONMENT"
    CDK_CMD="$CDK_CMD --profile $PROFILE"
    CDK_CMD="$CDK_CMD --region $REGION"
    CDK_CMD="$CDK_CMD $CDK_VERBOSE"
    
    if [ "$VERBOSE" = true ]; then
        print_status "Running: $CDK_CMD"
    fi
    
    # Execute deployment
    eval $CDK_CMD
    
    if [ $? -eq 0 ]; then
        print_status "Deployment completed successfully!"
        
        # Show outputs
        print_status "Stack outputs:"
        aws cloudformation describe-stacks \
            --stack-name "$STACK_NAME" \
            --region "$REGION" \
            --profile "$PROFILE" \
            --query 'Stacks[0].Outputs' \
            --output table
        
        # Show stack URL if available
        API_URL=$(aws cloudformation describe-stacks \
            --stack-name "$STACK_NAME" \
            --region "$REGION" \
            --profile "$PROFILE" \
            --query 'Stacks[0].Outputs[?OutputKey==`ApiGatewayUrl`].OutputValue' \
            --output text 2>/dev/null || echo "")
        
        if [ ! -z "$API_URL" ]; then
            print_status "API Gateway URL: $API_URL"
        fi
        
        # Show dashboard URL
        DASHBOARD_URL="https://$REGION.console.aws.amazon.com/cloudwatch/home?region=$REGION#dashboards:name=video-archiving-main-$ENVIRONMENT"
        print_status "CloudWatch Dashboard: $DASHBOARD_URL"
        
    else
        print_error "Deployment failed!"
        exit 1
    fi
fi

print_header "Deployment Summary"
print_status "Environment: $ENVIRONMENT"
print_status "Region: $REGION"
print_status "Stack: $STACK_NAME"
print_status "Status: $([ "$DRY_RUN" = true ] && echo "Dry Run" || echo "Deployed")"

print_status "Deployment process completed!"