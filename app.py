#!/usr/bin/env python3
import os
import aws_cdk as cdk
from stacks.network_stack import NetworkStack
from stacks.kms_stack import KmsStack
from stacks.iam_stack import IamStack
from stacks.sqs_stack import SqsStack
from stacks.eventbridge_stack import EventBridgeStack
from stacks.auth_stack import AuthStack
from stacks.apigw_stack import ApiGwStack
from stacks.dynamodb_stack import DynamoDbStack
from stacks.s3_stack import S3Stack
from stacks.neptune_stack import NeptuneStack
from stacks.opensearch_stack import OpenSearchStack
from stacks.openclaw_stack import OpenClawStack
from stacks.build_stack import BuildStack
from stacks.observability_stack import ObservabilityStack
from stacks.security_stack import SecurityStack

app = cdk.App()

# Read target account and region from CDK environment variables
env = cdk.Environment(
    account=os.environ.get('CDK_DEFAULT_ACCOUNT'),
    region=os.environ.get('CDK_DEFAULT_REGION', 'us-east-1'),
)

# Infrastructure foundation
network = NetworkStack(app, 'AgarthaNetwork', env=env)
kms = KmsStack(app, 'AgarthaKms', env=env)
iam = IamStack(app, 'AgarthaIam', network=network, env=env)
sqs = SqsStack(app, 'AgarthaSqs', env=env)
eb = EventBridgeStack(app, 'AgarthaEventBridge', env=env)

# Auth & API
auth = AuthStack(app, 'AgarthaAuth', env=env)
apigw = ApiGwStack(app, 'AgarthaApiGw', auth_stack=auth, env=env)

# Data layer
dynamo = DynamoDbStack(app, 'AgarthaDynamo', kms_stack=kms, env=env)
s3 = S3Stack(app, 'AgarthaS3', kms_stack=kms, env=env)
neptune = NeptuneStack(app, 'AgarthaNeptune', network=network, kms_stack=kms, env=env)
opensearch = OpenSearchStack(app, 'AgarthaOpenSearch', network=network, env=env)

# OpenClaw agent
openclaw = OpenClawStack(
    app, 'AgarthaOpenClaw',
    vpc=network.vpc,
    ecs_sg=network.ecs_sg,
    env=env
)

# CodeBuild - builds & pushes OpenClaw Docker image to ECR within AWS
build = BuildStack(
    app, 'AgarthaBuild',
    ecr_repo=openclaw.ecr_repo,
    source_bucket=s3.lambda_packages,
    s3_kms_key=kms.s3_key,
    env=env
)
build.add_dependency(openclaw)  # ECR repo must exist before build project

# Observability & Security
observability = ObservabilityStack(
    app, 'AgarthaObservability',
    ops_topic=eb.alerts_topic,
    env=env
)
security = SecurityStack(
    app, 'AgarthaSecurity',
    ops_topic=eb.alerts_topic,
    env=env
)

app.synth()
