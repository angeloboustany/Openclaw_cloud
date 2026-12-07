from aws_cdk import (
    Stack,
    Duration,
    aws_sqs as sqs,
    aws_cloudwatch as cloudwatch,
    aws_cloudwatch_actions as cw_actions,
    aws_sns as sns,
)
from constructs import Construct


class SqsStack(Stack):
    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        # Dead-letter queue
        self.dlq = sqs.Queue(
            self, "IngestionDlq",
            queue_name="agartha-ingestion-dlq.fifo",
            fifo=True,
            content_based_deduplication=True,
            retention_period=Duration.days(14),
        )

        # Main ingestion queue
        self.ingestion_queue = sqs.Queue(
            self, "IngestionQueue",
            queue_name="agartha-ingestion.fifo",
            fifo=True,
            content_based_deduplication=True,
            visibility_timeout=Duration.seconds(300),
            dead_letter_queue=sqs.DeadLetterQueue(
                max_receive_count=3,
                queue=self.dlq,
            ),
        )

        # SNS topic for CloudWatch alarms
        self.alerts_topic = sns.Topic(
            self, "AgarthaAlerts",
            topic_name="agartha-alerts",
            display_name="Agartha Platform Alerts",
        )

        # CloudWatch alarm on DLQ depth > 0
        dlq_alarm = cloudwatch.Alarm(
            self, "DlqDepthAlarm",
            alarm_name="agartha-ingestion-dlq-depth",
            alarm_description="Messages in ingestion DLQ - investigate pipeline failures",
            metric=self.dlq.metric_approximate_number_of_messages_visible(
                period=Duration.minutes(1),
            ),
            threshold=0,
            comparison_operator=cloudwatch.ComparisonOperator.GREATER_THAN_THRESHOLD,
            evaluation_periods=1,
            treat_missing_data=cloudwatch.TreatMissingData.NOT_BREACHING,
        )
        dlq_alarm.add_alarm_action(cw_actions.SnsAction(self.alerts_topic))
