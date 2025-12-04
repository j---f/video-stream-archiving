#!/usr/bin/env python3
import os
import aws_cdk as cdk

from stacks.video_archiving_main_stack import VideoArchivingMainStack

# Get environment configuration
environment = os.getenv("CDK_ENVIRONMENT", "dev")
aws_env = cdk.Environment(
    account=os.getenv("CDK_DEFAULT_ACCOUNT"),
    region=os.getenv("CDK_DEFAULT_REGION")
)

app = cdk.App()

# Main video archiving stack
VideoArchivingMainStack(
    app,
    f"VideoArchiving{environment.title()}Stack",
    env=aws_env,
    description=f"Live Video Stream Archiving System - {environment.title()} Environment",
    environment_name=environment,
    # Enable termination protection for production
    termination_protection=(environment == "prod")
)

app.synth()