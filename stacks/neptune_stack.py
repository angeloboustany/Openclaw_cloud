"""
Neptune Serverless Stack - uses stable L1 CfnDBCluster constructs.
No alpha packages required.
"""
from aws_cdk import (
    Stack, CfnOutput, RemovalPolicy,
    aws_neptune as neptune,
    aws_ec2 as ec2,
)
from constructs import Construct


class NeptuneStack(Stack):
    def __init__(self, scope: Construct, construct_id: str,
                 network, kms_stack, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        # Subnet group using private subnets
        private_subnets = network.vpc.select_subnets(
            subnet_type=ec2.SubnetType.PRIVATE_WITH_EGRESS
        )
        subnet_ids = [s.subnet_id for s in private_subnets.subnets]

        subnet_group = neptune.CfnDBSubnetGroup(
            self, 'NeptuneSubnetGroup',
            db_subnet_group_description='Agartha Neptune subnet group',
            subnet_ids=subnet_ids,
            db_subnet_group_name='agartha-neptune-subnet-group',
        )

        # Neptune Serverless cluster
        self.cluster = neptune.CfnDBCluster(
            self, 'AgarthaNeptune',
            db_cluster_identifier='agartha-neptune',
            engine_version='1.3.2.1',
            db_subnet_group_name=subnet_group.ref,
            vpc_security_group_ids=[network.neptune_sg.security_group_id],
            storage_encrypted=True,
            kms_key_id=kms_stack.neptune_key.key_arn,
            deletion_protection=False,
            serverless_scaling_configuration=neptune.CfnDBCluster.ServerlessScalingConfigurationProperty(
                min_capacity=1,
                max_capacity=8,
            ),
        )
        self.cluster.add_dependency(subnet_group)

        self.cluster_endpoint = self.cluster.attr_endpoint
        self.cluster_port = self.cluster.attr_port

        CfnOutput(self, 'NeptuneEndpoint',
                  value=self.cluster_endpoint,
                  export_name='AgarthaNeptuneEndpoint')
        CfnOutput(self, 'NeptunePort',
                  value=self.cluster_port,
                  export_name='AgarthaNeptunePort')
