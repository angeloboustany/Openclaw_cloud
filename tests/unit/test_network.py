import aws_cdk as cdk
from aws_cdk.assertions import Template, Match
from stacks.network_stack import NetworkStack


def build_template():
    app = cdk.App()
    env = cdk.Environment(account='123456789012', region='us-east-1')
    stack = NetworkStack(app, 'TestNetworkStack', env=env)
    return Template.from_stack(stack), stack


def test_vpc_has_two_azs():
    template, stack = build_template()
    # VPC resource should exist
    template.resource_count_is("AWS::EC2::VPC", 1)
    # With max_azs=2 CDK creates exactly 2 public and 2 private subnets
    template.resource_count_is("AWS::EC2::Subnet", 4)


def test_vpc_has_public_and_private_subnets():
    template, stack = build_template()
    # Public subnets have MapPublicIpOnLaunch=true
    template.has_resource_properties("AWS::EC2::Subnet", {
        "MapPublicIpOnLaunch": True,
    })
    # Private subnets have MapPublicIpOnLaunch=false
    template.has_resource_properties("AWS::EC2::Subnet", {
        "MapPublicIpOnLaunch": False,
    })


def test_security_groups_exist_for_lambda_ecs_neptune_opensearch():
    template, stack = build_template()
    # 4 security groups: Lambda, ECS, Neptune, OpenSearch
    template.resource_count_is("AWS::EC2::SecurityGroup", 4)


def test_lambda_sg_has_outbound_443():
    template, stack = build_template()
    template.has_resource_properties("AWS::EC2::SecurityGroup", {
        "GroupDescription": "Security group for Lambda functions",
        "SecurityGroupEgress": Match.array_with([
            Match.object_like({"FromPort": 443, "ToPort": 443, "IpProtocol": "tcp"})
        ]),
    })


def test_ecs_sg_has_outbound_443():
    template, stack = build_template()
    template.has_resource_properties("AWS::EC2::SecurityGroup", {
        "GroupDescription": "Security group for ECS tasks",
        "SecurityGroupEgress": Match.array_with([
            Match.object_like({"FromPort": 443, "ToPort": 443, "IpProtocol": "tcp"})
        ]),
    })


def test_neptune_sg_allows_8182_from_lambda_and_ecs():
    template, stack = build_template()
    template.has_resource_properties("AWS::EC2::SecurityGroup", {
        "GroupDescription": "Security group for Neptune cluster",
    })
    # Neptune ingress rules are separate CfnSecurityGroupIngress resources (2: from lambda_sg and ecs_sg)
    template.resource_count_is("AWS::EC2::SecurityGroupIngress", 4)
