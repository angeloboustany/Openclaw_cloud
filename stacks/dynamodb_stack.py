from aws_cdk import (
    Stack,
    RemovalPolicy,
    aws_dynamodb as dynamodb,
)
from constructs import Construct
from stacks.kms_stack import KmsStack


class DynamoDbStack(Stack):
    def __init__(self, scope: Construct, construct_id: str, kms_stack: KmsStack, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        encryption = dynamodb.TableEncryption.CUSTOMER_MANAGED
        key = kms_stack.dynamodb_key

        def make_table(id_, name, pk, pk_type=dynamodb.AttributeType.STRING,
                       sk=None, sk_type=dynamodb.AttributeType.STRING,
                       ttl_attr=None):
            kwargs_ = dict(
                table_name=name,
                partition_key=dynamodb.Attribute(name=pk, type=pk_type),
                billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
                encryption=encryption,
                encryption_key=key,
                point_in_time_recovery=True,
                removal_policy=RemovalPolicy.RETAIN,
            )
            if sk:
                kwargs_['sort_key'] = dynamodb.Attribute(name=sk, type=sk_type)
            if ttl_attr:
                kwargs_['time_to_live_attribute'] = ttl_attr
            return dynamodb.Table(self, id_, **kwargs_)

        self.subscriptions = make_table("Subscriptions", "agartha-subscriptions", "subscription_id")
        self.alerts = make_table("Alerts", "agartha-alerts", "alert_id")
        self.alert_conditions = make_table("AlertConditions", "agartha-alert-conditions", "condition_id")
        self.playbooks = make_table("Playbooks", "agartha-playbooks", "playbook_id", sk="version")
        self.intel_items = make_table("IntelItems", "agartha-intel-items", "item_id")
        self.watches = make_table("Watches", "agartha-watches", "watch_id")
        self.tools = make_table(
            "Tools", "agartha-tools", "tool_id",
            sk="version", sk_type=dynamodb.AttributeType.NUMBER,
        )
        self.skills = make_table("Skills", "agartha-skills", "skill_id", sk="version")
        self.module_registry = make_table("ModuleRegistry", "agartha-module-registry", "module_name")
        self.orchestrator_tasks = make_table(
            "OrchestratorTasks", "agartha-orchestrator-tasks",
            "request_id", sk="task_id", ttl_attr="expires_at",
        )
        self.session_memory = make_table(
            "SessionMemory", "agartha-session-memory",
            "user_id", ttl_attr="expires_at",
        )
        self.feeds = make_table("Feeds", "agartha-feeds", "feed_id")
        self.notification_rate_limit = make_table(
            "NotificationRateLimit", "agartha-notification-rate-limit",
            "user_id", sk="window", ttl_attr="expires_at",
        )
        self.dedup = make_table(
            "Dedup", "agartha-dedup",
            "content_hash", ttl_attr="expires_at",
        )

        # GSI on intel_items for feed_id lookups
        self.intel_items.add_global_secondary_index(
            index_name="feed_id-index",
            partition_key=dynamodb.Attribute(name="feed_id", type=dynamodb.AttributeType.STRING),
            projection_type=dynamodb.ProjectionType.ALL,
        )
