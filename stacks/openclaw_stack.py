"""
OpenClaw ECS Fargate Stack - deploys the OpenClaw agent as a containerized service.
Includes ECR repository, ECS cluster, task definition, service, and auto-scaling.
"""
from aws_cdk import (
    Stack, Duration, RemovalPolicy, CfnOutput,
    aws_ecs as ecs,
    aws_ecs_patterns as ecs_patterns,
    aws_ecr as ecr,
    aws_iam as iam,
    aws_secretsmanager as secretsmanager,
    aws_ec2 as ec2,
    aws_efs as efs,
    aws_applicationautoscaling as autoscaling,
)
from constructs import Construct


class OpenClawStack(Stack):
    def __init__(self, scope: Construct, construct_id: str,
                 vpc, ecs_sg, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        # ECR Repository
        repo = ecr.Repository(
            self, 'OpenClawRepo',
            repository_name='agartha-openclaw',
            removal_policy=RemovalPolicy.DESTROY,
            empty_on_delete=True,
        )
        self.ecr_repo = repo  # exposed for BuildStack

        # Secrets
        telegram_token = secretsmanager.Secret(
            self, 'TelegramBotToken',
            secret_name='agartha/telegram-bot-token',
            description='Telegram bot token for OpenClaw agent',
        )

        # Note: OpenClaw uses Anthropic API directly (not Bedrock) for the agent interface.
        # The pipeline Lambdas use Bedrock. This keeps OpenClaw config simple.
        anthropic_key = secretsmanager.Secret(
            self, 'AnthropicApiKey',
            secret_name='agartha/anthropic-api-key',
            description='Anthropic API key for OpenClaw LLM',
        )

        platform_jwt = secretsmanager.Secret(
            self, 'PlatformJwt',
            secret_name='agartha/platform-jwt',
            description='JWT token for OpenClaw to call the Agartha API',
        )

        # ECS Cluster
        cluster = ecs.Cluster(
            self, 'OpenClawCluster',
            cluster_name='agartha-openclaw',
            vpc=vpc,
        )

        # EFS - persists OpenClaw state across container restarts
        # Stores generated auth tokens, device pairings, session memory, etc.
        # Without this, every redeployment generates a new gateway.auth.token
        # and Telegram's registered device gets a token mismatch error.
        efs_sg = ec2.SecurityGroup(
            self, 'EfsSg',
            vpc=vpc,
            description='Allow ECS tasks to reach EFS',
            allow_all_outbound=False,
        )
        efs_sg.add_ingress_rule(
            peer=ecs_sg,
            connection=ec2.Port.tcp(2049),
            description='NFS from ECS tasks',
        )

        openclaw_fs = efs.FileSystem(
            self, 'OpenClawFs',
            vpc=vpc,
            file_system_name='agartha-openclaw-state',
            vpc_subnets=ec2.SubnetSelection(subnet_type=ec2.SubnetType.PRIVATE_WITH_EGRESS),
            security_group=efs_sg,
            encrypted=True,
            removal_policy=RemovalPolicy.RETAIN,   # keep state on stack destroy
        )

        # Access Point - ensures the EFS root is owned by node (UID 1000)
        # so the non-root container can read/write state files.
        access_point = openclaw_fs.add_access_point(
            'OpenClawAP',
            path='/openclaw',
            create_acl=efs.Acl(owner_uid='1000', owner_gid='1000', permissions='755'),
            posix_user=efs.PosixUser(uid='1000', gid='1000'),
        )

        # Task Role
        task_role = iam.Role(
            self, 'OpenClawTaskRole',
            assumed_by=iam.ServicePrincipal('ecs-tasks.amazonaws.com'),
            role_name='AagarthaOpenClawTaskRole',
        )
        # Allow reading secrets
        telegram_token.grant_read(task_role)
        anthropic_key.grant_read(task_role)
        platform_jwt.grant_read(task_role)

        # Allow EFS access
        openclaw_fs.grant_read_write(task_role)

        # Allow ECS Exec (SSM) for debugging
        task_role.add_to_policy(iam.PolicyStatement(
            actions=[
                'ssmmessages:CreateControlChannel',
                'ssmmessages:CreateDataChannel',
                'ssmmessages:OpenControlChannel',
                'ssmmessages:OpenDataChannel',
            ],
            resources=['*'],
        ))

        # Task Definition
        task_def = ecs.FargateTaskDefinition(
            self, 'OpenClawTaskDef',
            cpu=1024,
            memory_limit_mib=4096,
            task_role=task_role,
        )

        # Mount EFS at the OpenClaw state directory
        task_def.add_volume(
            name='openclaw-state',
            efs_volume_configuration=ecs.EfsVolumeConfiguration(
                file_system_id=openclaw_fs.file_system_id,
                transit_encryption='ENABLED',
                authorization_config=ecs.AuthorizationConfig(
                    iam='ENABLED',
                    access_point_id=access_point.access_point_id,
                ),
            ),
        )

        container = task_def.add_container(
            'openclaw',
            image=ecs.ContainerImage.from_ecr_repository(repo, tag='latest'),
            logging=ecs.LogDrivers.aws_logs(stream_prefix='openclaw'),
            environment={
                'OPENCLAW_MODEL': 'claude-sonnet-4-6',
                'NODE_ENV': 'production',
            },
            secrets={
                'TELEGRAM_BOT_TOKEN': ecs.Secret.from_secrets_manager(telegram_token),
                'ANTHROPIC_API_KEY': ecs.Secret.from_secrets_manager(anthropic_key),
                'PLATFORM_JWT': ecs.Secret.from_secrets_manager(platform_jwt),
            },
            health_check=ecs.HealthCheck(
                command=['CMD-SHELL', 'wget -q -O- http://localhost:18789/health || exit 1'],
                interval=Duration.seconds(60),
                timeout=Duration.seconds(10),
                retries=5,
                start_period=Duration.seconds(120),
            ),
        )
        container.add_port_mappings(ecs.PortMapping(container_port=18789))

        # Persist .openclaw state (auth tokens, device pairings) across restarts
        container.add_mount_points(ecs.MountPoint(
            container_path='/home/node/.openclaw',
            source_volume='openclaw-state',
            read_only=False,
        ))

        # ECS Service
        service = ecs.FargateService(
            self, 'OpenClawService',
            cluster=cluster,
            task_definition=task_def,
            service_name='agartha-openclaw',
            desired_count=0,  # Start at 0 until Docker image is pushed to ECR
            security_groups=[ecs_sg],
            vpc_subnets=ec2.SubnetSelection(subnet_type=ec2.SubnetType.PRIVATE_WITH_EGRESS),
            assign_public_ip=False,
            circuit_breaker=ecs.DeploymentCircuitBreaker(rollback=False),
            health_check_grace_period=Duration.seconds(300),
        )

        # Auto Scaling (scale to 0 during inactivity)
        scaling = service.auto_scale_task_count(
            min_capacity=0,
            max_capacity=2,
        )
        # Scale down to 0 at 2 AM UTC, scale up to 1 at 6 AM UTC
        scaling.scale_on_schedule(
            'ScaleDownNight',
            schedule=autoscaling.Schedule.cron(hour='2', minute='0'),
            min_capacity=0,
            max_capacity=0,
        )
        scaling.scale_on_schedule(
            'ScaleUpMorning',
            schedule=autoscaling.Schedule.cron(hour='6', minute='0'),
            min_capacity=1,
            max_capacity=1,
        )

        # Outputs
        CfnOutput(self, 'EcrRepoUri', value=repo.repository_uri)
        CfnOutput(self, 'ClusterName', value=cluster.cluster_name)
        CfnOutput(self, 'ServiceName', value=service.service_name)
