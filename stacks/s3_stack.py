from aws_cdk import (
    Stack,
    RemovalPolicy,
    aws_s3 as s3,
    Duration,
)
from constructs import Construct
from stacks.kms_stack import KmsStack


class S3Stack(Stack):
    def __init__(self, scope: Construct, construct_id: str, kms_stack: KmsStack, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        encryption = s3.BucketEncryption.KMS
        key = kms_stack.s3_key

        # Intel archive bucket - versioning, KMS, intelligent tiering after 30 days
        self.intel_archive = s3.Bucket(
            self, "IntelArchive",
            bucket_name="agartha-intel-archive",
            versioned=True,
            encryption=encryption,
            encryption_key=key,
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            enforce_ssl=True,
            removal_policy=RemovalPolicy.RETAIN,
            lifecycle_rules=[
                s3.LifecycleRule(
                    id="IntelligentTiering",
                    enabled=True,
                    transitions=[
                        s3.Transition(
                            storage_class=s3.StorageClass.INTELLIGENT_TIERING,
                            transition_after=Duration.days(30),
                        )
                    ],
                )
            ],
        )

        # Documents bucket - same security, no lifecycle rule
        self.documents = s3.Bucket(
            self, "Documents",
            bucket_name="agartha-documents",
            versioned=True,
            encryption=encryption,
            encryption_key=key,
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            enforce_ssl=True,
            removal_policy=RemovalPolicy.RETAIN,
        )

        # Lambda packages bucket - versioning, KMS
        self.lambda_packages = s3.Bucket(
            self, "LambdaPackages",
            bucket_name="agartha-lambda-packages",
            versioned=True,
            encryption=encryption,
            encryption_key=key,
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            enforce_ssl=True,
            removal_policy=RemovalPolicy.RETAIN,
        )
