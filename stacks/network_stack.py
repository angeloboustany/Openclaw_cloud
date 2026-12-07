from aws_cdk import (
    Stack,
    aws_ec2 as ec2,
)
from constructs import Construct


class NetworkStack(Stack):
    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        self.vpc = ec2.Vpc(
            self, "AgarthaVpc",
            max_azs=2,
            nat_gateways=1,
            subnet_configuration=[
                ec2.SubnetConfiguration(
                    name="Public",
                    subnet_type=ec2.SubnetType.PUBLIC,
                    cidr_mask=24,
                ),
                ec2.SubnetConfiguration(
                    name="Private",
                    subnet_type=ec2.SubnetType.PRIVATE_WITH_EGRESS,
                    cidr_mask=24,
                ),
            ],
        )

        # Lambda security group - outbound 443 only
        self.lambda_sg = ec2.SecurityGroup(
            self, "LambdaSG",
            vpc=self.vpc,
            description="Security group for Lambda functions",
            allow_all_outbound=False,
        )
        self.lambda_sg.add_egress_rule(
            ec2.Peer.any_ipv4(), ec2.Port.tcp(443), "Allow HTTPS outbound"
        )

        # ECS security group - outbound 443 only
        self.ecs_sg = ec2.SecurityGroup(
            self, "EcsSG",
            vpc=self.vpc,
            description="Security group for ECS tasks",
            allow_all_outbound=False,
        )
        self.ecs_sg.add_egress_rule(
            ec2.Peer.any_ipv4(), ec2.Port.tcp(443), "Allow HTTPS outbound"
        )
        self.ecs_sg.add_egress_rule(
            ec2.Peer.any_ipv4(), ec2.Port.tcp(2049), "Allow NFS to EFS"
        )

        # Neptune security group - inbound 8182 from Lambda and ECS
        self.neptune_sg = ec2.SecurityGroup(
            self, "NeptuneSG",
            vpc=self.vpc,
            description="Security group for Neptune cluster",
            allow_all_outbound=False,
        )
        self.neptune_sg.add_ingress_rule(
            self.lambda_sg, ec2.Port.tcp(8182), "Allow Gremlin from Lambda"
        )
        self.neptune_sg.add_ingress_rule(
            self.ecs_sg, ec2.Port.tcp(8182), "Allow Gremlin from ECS"
        )

        # OpenSearch security group - inbound 443 from Lambda and ECS
        self.opensearch_sg = ec2.SecurityGroup(
            self, "OpenSearchSG",
            vpc=self.vpc,
            description="Security group for OpenSearch collection",
            allow_all_outbound=False,
        )
        self.opensearch_sg.add_ingress_rule(
            self.lambda_sg, ec2.Port.tcp(443), "Allow HTTPS from Lambda"
        )
        self.opensearch_sg.add_ingress_rule(
            self.ecs_sg, ec2.Port.tcp(443), "Allow HTTPS from ECS"
        )
