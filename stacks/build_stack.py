"""
BuildStack - AWS CodeBuild project that builds the OpenClaw Docker image
and pushes it directly to ECR, entirely within AWS (no local Docker needed).

Usage:
  cdk deploy AgarthaBuild
  aws codebuild start-build --project-name agartha-openclaw-build
"""
from aws_cdk import (
    Stack, CfnOutput,
    aws_codebuild as codebuild,
    aws_ecr as ecr,
    aws_iam as iam,
    aws_logs as logs,
    aws_s3 as s3,
    aws_kms as kms,
)
from constructs import Construct


class BuildStack(Stack):
    def __init__(self, scope: Construct, construct_id: str,
                 ecr_repo: ecr.IRepository,
                 source_bucket: s3.IBucket,
                 s3_kms_key: kms.IKey,
                 **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        # Build Role
        build_role = iam.Role(
            self, 'CodeBuildRole',
            assumed_by=iam.ServicePrincipal('codebuild.amazonaws.com'),
            role_name='AagarthaCodeBuildRole',
        )

        # Allow CodeBuild to push to the ECR repo
        ecr_repo.grant_pull_push(build_role)

        # Allow CodeBuild to read the source zip from S3 (KMS-encrypted bucket)
        source_bucket.grant_read(build_role)
        s3_kms_key.grant_decrypt(build_role)

        # Allow CodeBuild to write logs
        build_role.add_to_policy(iam.PolicyStatement(
            actions=[
                'logs:CreateLogGroup',
                'logs:CreateLogStream',
                'logs:PutLogEvents',
            ],
            resources=['*'],
        ))

        # CodeBuild Project
        project = codebuild.Project(
            self, 'OpenClawBuildProject',
            project_name='agartha-openclaw-build',
            role=build_role,
            description='Builds the OpenClaw Docker image and pushes to ECR',

            # Source: openclaw/ folder zipped and uploaded to S3 by scripts/build.sh
            source=codebuild.Source.s3(
                bucket=source_bucket,
                path='builds/openclaw-source.zip',
            ),

            environment=codebuild.BuildEnvironment(
                build_image=codebuild.LinuxBuildImage.STANDARD_7_0,
                privileged=True,           # required for Docker-in-Docker
                compute_type=codebuild.ComputeType.SMALL,
            ),

            environment_variables={
                'AWS_ACCOUNT_ID': codebuild.BuildEnvironmentVariable(
                    value=self.account,
                ),
                'AWS_DEFAULT_REGION': codebuild.BuildEnvironmentVariable(
                    value=self.region,
                ),
                'ECR_REPO_URI': codebuild.BuildEnvironmentVariable(
                    value=ecr_repo.repository_uri,
                ),
                'IMAGE_TAG': codebuild.BuildEnvironmentVariable(
                    value='latest',
                ),
            },

            # Inline buildspec - no extra file needed in the repo
            build_spec=codebuild.BuildSpec.from_object({
                'version': '0.2',
                'phases': {
                    'pre_build': {
                        'commands': [
                            'echo Logging in to Amazon ECR...',
                            'aws ecr get-login-password --region $AWS_DEFAULT_REGION '
                            '| docker login --username AWS --password-stdin '
                            '$AWS_ACCOUNT_ID.dkr.ecr.$AWS_DEFAULT_REGION.amazonaws.com',
                        ]
                    },
                    'build': {
                        'commands': [
                            'echo Build started on `date`',
                            # Pull the openclaw/ folder from the repo.
                            # If using NO_SOURCE, you need to pass the source
                            # inline or switch to GitHub source below.
                            'docker build -t $ECR_REPO_URI:$IMAGE_TAG .',
                        ]
                    },
                    'post_build': {
                        'commands': [
                            'echo Pushing image to ECR...',
                            'docker push $ECR_REPO_URI:$IMAGE_TAG',
                            'echo Image push complete.',
                            # Optionally force ECS to redeploy with the new image
                            'aws ecs update-service '
                            '--cluster agartha-openclaw '
                            '--service agartha-openclaw '
                            '--force-new-deployment '
                            '--desired-count 1 || true',
                        ]
                    },
                },
            }),

            logging=codebuild.LoggingOptions(
                cloud_watch=codebuild.CloudWatchLoggingOptions(
                    log_group=logs.LogGroup(
                        self, 'BuildLogs',
                        log_group_name='/agartha/codebuild/openclaw',
                        retention=logs.RetentionDays.TWO_WEEKS,
                    )
                )
            ),
        )

        # Allow CodeBuild to force-redeploy the ECS service after a successful push
        build_role.add_to_policy(iam.PolicyStatement(
            actions=['ecs:UpdateService', 'ecs:DescribeServices'],
            resources=['*'],
        ))

        # Outputs
        CfnOutput(self, 'BuildProjectName', value=project.project_name)
        CfnOutput(self, 'TriggerCommand',
                  value=f'aws codebuild start-build --project-name {project.project_name}')
