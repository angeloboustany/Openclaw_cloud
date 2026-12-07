from aws_cdk import (
    Stack,
    CfnOutput,
    aws_kms as kms,
    RemovalPolicy,
)
from constructs import Construct


class KmsStack(Stack):
    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        self.s3_key = kms.Key(
            self, "S3Key",
            description="KMS key for S3 buckets",
            enable_key_rotation=True,
            removal_policy=RemovalPolicy.RETAIN,
        )

        self.dynamodb_key = kms.Key(
            self, "DynamoDbKey",
            description="KMS key for DynamoDB tables",
            enable_key_rotation=True,
            removal_policy=RemovalPolicy.RETAIN,
        )

        self.neptune_key = kms.Key(
            self, "NeptuneKey",
            description="KMS key for Neptune cluster",
            enable_key_rotation=True,
            removal_policy=RemovalPolicy.RETAIN,
        )

        self.opensearch_key = kms.Key(
            self, "OpenSearchKey",
            description="KMS key for OpenSearch collection",
            enable_key_rotation=True,
            removal_policy=RemovalPolicy.RETAIN,
        )

        CfnOutput(self, "S3KeyArn", value=self.s3_key.key_arn, export_name="AgarthaS3KeyArn")
        CfnOutput(self, "DynamoDbKeyArn", value=self.dynamodb_key.key_arn, export_name="AgarthaDynamoDbKeyArn")
        CfnOutput(self, "NeptuneKeyArn", value=self.neptune_key.key_arn, export_name="AgarthaNeptuneKeyArn")
        CfnOutput(self, "OpenSearchKeyArn", value=self.opensearch_key.key_arn, export_name="AgarthaOpenSearchKeyArn")
