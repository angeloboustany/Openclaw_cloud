from aws_cdk import (
    Stack,
    aws_iam as iam,
)
from constructs import Construct
from stacks.network_stack import NetworkStack


class IamStack(Stack):
    def __init__(self, scope: Construct, construct_id: str, network: NetworkStack, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        account = self.account
        region = self.region

        # Pipeline Lambda role
        self.pipeline_lambda_role = iam.Role(
            self, "PipelineLambdaRole",
            assumed_by=iam.ServicePrincipal("lambda.amazonaws.com"),
            description="Execution role for pipeline Lambda functions",
        )

        self.pipeline_lambda_role.add_to_policy(iam.PolicyStatement(
            actions=["sqs:ReceiveMessage", "sqs:DeleteMessage", "sqs:SendMessage", "sqs:GetQueueAttributes"],
            resources=[f"arn:aws:sqs:{region}:{account}:agartha-*"],
        ))

        self.pipeline_lambda_role.add_to_policy(iam.PolicyStatement(
            actions=["dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:UpdateItem", "dynamodb:Query"],
            resources=[
                f"arn:aws:dynamodb:{region}:{account}:table/agartha-*",
                f"arn:aws:dynamodb:{region}:{account}:table/agartha-*/index/*",
            ],
        ))

        self.pipeline_lambda_role.add_to_policy(iam.PolicyStatement(
            actions=["s3:PutObject", "s3:GetObject"],
            resources=[f"arn:aws:s3:::agartha-intel-archive/*"],
        ))

        self.pipeline_lambda_role.add_to_policy(iam.PolicyStatement(
            actions=["logs:CreateLogGroup", "logs:CreateLogStream", "logs:PutLogEvents"],
            resources=["*"],
        ))

        self.pipeline_lambda_role.add_to_policy(iam.PolicyStatement(
            actions=["xray:PutTraceSegments", "xray:PutTelemetryRecords"],
            resources=["*"],
        ))

        # API Lambda role
        self.api_lambda_role = iam.Role(
            self, "ApiLambdaRole",
            assumed_by=iam.ServicePrincipal("lambda.amazonaws.com"),
            description="Execution role for API Lambda functions",
        )

        self.api_lambda_role.add_to_policy(iam.PolicyStatement(
            actions=[
                "dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:UpdateItem",
                "dynamodb:Query", "dynamodb:DeleteItem",
            ],
            resources=[
                f"arn:aws:dynamodb:{region}:{account}:table/agartha-*",
                f"arn:aws:dynamodb:{region}:{account}:table/agartha-*/index/*",
            ],
        ))

        self.api_lambda_role.add_to_policy(iam.PolicyStatement(
            actions=["logs:CreateLogGroup", "logs:CreateLogStream", "logs:PutLogEvents"],
            resources=["*"],
        ))

        self.api_lambda_role.add_to_policy(iam.PolicyStatement(
            actions=["xray:PutTraceSegments", "xray:PutTelemetryRecords"],
            resources=["*"],
        ))

        # ECS task role
        self.ecs_task_role = iam.Role(
            self, "EcsTaskRole",
            assumed_by=iam.ServicePrincipal("ecs-tasks.amazonaws.com"),
            description="Task role for ECS Fargate tasks",
        )

        self.ecs_task_role.add_to_policy(iam.PolicyStatement(
            actions=["dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:UpdateItem", "dynamodb:Query"],
            resources=[
                f"arn:aws:dynamodb:{region}:{account}:table/agartha-*",
                f"arn:aws:dynamodb:{region}:{account}:table/agartha-*/index/*",
            ],
        ))

        self.ecs_task_role.add_to_policy(iam.PolicyStatement(
            actions=["ssm:GetParameter", "ssm:GetParameters"],
            resources=[f"arn:aws:ssm:{region}:{account}:parameter/agartha/*"],
        ))

        self.ecs_task_role.add_to_policy(iam.PolicyStatement(
            actions=["secretsmanager:GetSecretValue"],
            resources=[f"arn:aws:secretsmanager:{region}:{account}:secret:agartha/*"],
        ))

        self.ecs_task_role.add_to_policy(iam.PolicyStatement(
            actions=["logs:CreateLogGroup", "logs:CreateLogStream", "logs:PutLogEvents"],
            resources=["*"],
        ))
