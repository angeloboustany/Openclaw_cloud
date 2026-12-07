from aws_cdk import (
    Stack,
    aws_events as events,
    aws_sns as sns,
)
from constructs import Construct


class EventBridgeStack(Stack):
    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        # Custom EventBridge bus for pipeline events
        self.pipeline_bus = events.EventBus(
            self, "AagarthaPipelineBus",
            event_bus_name="agartha-pipeline",
        )

        # Default SNS topic for CloudWatch alarms (shared across stacks)
        self.alerts_topic = sns.Topic(
            self, "AgarthaAlertsTopic",
            topic_name="agartha-alerts-eb",
            display_name="Agartha Platform Alerts",
        )
