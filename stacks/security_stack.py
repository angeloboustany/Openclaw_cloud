"""
Security Stack - vulnerability alerting and IAM guardrails.
AWS Inspector is enabled manually in the console or via CLI.
"""
from aws_cdk import (
    Stack, Duration, CfnOutput,
    aws_sns as sns,
    aws_cloudwatch as cloudwatch,
    aws_cloudwatch_actions as cw_actions,
    aws_iam as iam,
)
from constructs import Construct


class SecurityStack(Stack):
    def __init__(self, scope: Construct, construct_id: str,
                 ops_topic: sns.Topic, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        # IAM deny-wildcard managed policy
        # Attach to Lambda roles to enforce least-privilege as a guardrail
        self.deny_wildcard_policy = iam.ManagedPolicy(
            self, 'DenyWildcardResources',
            managed_policy_name='Agartha-DenyWildcardResources',
            description='Prevents accidental wildcard resource grants',
            statements=[
                iam.PolicyStatement(
                    sid='DenyWildcardS3',
                    effect=iam.Effect.DENY,
                    actions=['s3:*'],
                    not_resources=[
                        f'arn:aws:s3:::agartha-*',
                        f'arn:aws:s3:::agartha-*/*',
                    ],
                )
            ]
        )

        # Note: Enable AWS Inspector v2 manually
        # Run in AWS CLI after deploy:
        # aws inspector2 enable --resource-types ECR LAMBDA --region us-east-1

        CfnOutput(self, 'SecurityPolicyArn',
                  value=self.deny_wildcard_policy.managed_policy_arn)
        CfnOutput(self, 'InspectorNote',
                  value='Enable Inspector v2 manually: aws inspector2 enable --resource-types ECR LAMBDA')
