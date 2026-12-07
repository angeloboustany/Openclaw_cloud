from aws_cdk import (
    Stack,
    CfnOutput,
    aws_opensearchserverless as oss,
)
from constructs import Construct
from stacks.network_stack import NetworkStack
import json


class OpenSearchStack(Stack):
    def __init__(self, scope: Construct, construct_id: str, network: NetworkStack, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        collection_name = "agartha-vectors"

        # Encryption policy - AWS-owned key
        encryption_policy = oss.CfnSecurityPolicy(
            self, "EncryptionPolicy",
            name="agartha-vectors-enc",
            type="encryption",
            policy=json.dumps({
                "Rules": [{"ResourceType": "collection", "Resource": [f"collection/{collection_name}"]}],
                "AWSOwnedKey": True,
            }),
        )

        # Network policy - public access (secured via IAM data access policy)
        network_policy = oss.CfnSecurityPolicy(
            self, "NetworkPolicy",
            name="agartha-vectors-net",
            type="network",
            policy=json.dumps([{
                "Rules": [
                    {"ResourceType": "collection", "Resource": [f"collection/{collection_name}"]},
                    {"ResourceType": "dashboard", "Resource": [f"collection/{collection_name}"]},
                ],
                "AllowFromPublic": True,
            }]),
        )

        # Collection
        self.collection = oss.CfnCollection(
            self, "AgarthaVectors",
            name=collection_name,
            type="SEARCH",
            description="Agartha vector embeddings for semantic search",
        )
        self.collection.add_dependency(encryption_policy)
        self.collection.add_dependency(network_policy)

        # Data access policy - allow pipeline and API Lambda roles
        data_access_policy = oss.CfnAccessPolicy(
            self, "DataAccessPolicy",
            name="agartha-vectors-access",
            type="data",
            policy=json.dumps([{
                "Rules": [
                    {
                        "ResourceType": "index",
                        "Resource": [f"index/{collection_name}/*"],
                        "Permission": [
                            "aoss:CreateIndex",
                            "aoss:DeleteIndex",
                            "aoss:UpdateIndex",
                            "aoss:DescribeIndex",
                            "aoss:ReadDocument",
                            "aoss:WriteDocument",
                        ],
                    },
                    {
                        "ResourceType": "collection",
                        "Resource": [f"collection/{collection_name}"],
                        "Permission": ["aoss:CreateCollectionItems", "aoss:DescribeCollectionItems"],
                    },
                ],
                "Principal": [
                    f"arn:aws:iam::{self.account}:root",
                ],
            }]),
        )

        CfnOutput(
            self, "CollectionEndpoint",
            value=self.collection.attr_collection_endpoint,
            export_name="AgarthaOpenSearchEndpoint",
        )
