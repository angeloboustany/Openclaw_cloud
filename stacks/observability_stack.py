"""
Observability Stack - CloudWatch Log Groups, Metrics, Alarms, X-Ray tracing.
"""
from aws_cdk import (
    Stack, Duration, CfnOutput,
    aws_cloudwatch as cloudwatch,
    aws_cloudwatch_actions as cw_actions,
    aws_logs as logs,
    aws_sns as sns,
)
from constructs import Construct


class ObservabilityStack(Stack):
    def __init__(self, scope: Construct, construct_id: str,
                 ops_topic: sns.Topic, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        retention = logs.RetentionDays.ONE_MONTH

        # Log Groups (30-day retention)
        services = [
            'agartha-feed-poller', 'agartha-filter-score-dedup',
            'agartha-s3-writer', 'agartha-extractor', 'agartha-graph-linker',
            'agartha-graph-writer', 'agartha-watch-evaluator',
            'agartha-alert-evaluator', 'agartha-notification-dispatcher',
            'agartha-subscription-matcher', 'agartha-orchestrator',
            'agartha-ontology-query', 'agartha-health',
            'agartha-openclaw',
        ]
        for svc in services:
            logs.LogGroup(
                self, f'LogGroup{svc.replace("-", "")}',
                log_group_name=f'/agartha/{svc}',
                retention=retention,
            )

        # CloudWatch Metrics Dashboard
        dashboard = cloudwatch.Dashboard(
            self, 'AagarthaDashboard',
            dashboard_name='Agartha-Intelligence-Platform',
        )

        # Error Rate Alarm (> 5% in 5-minute window)
        error_metric = cloudwatch.Metric(
            namespace='Agartha/Pipeline',
            metric_name='ErrorRate',
            period=Duration.minutes(5),
            statistic='Average',
        )
        error_alarm = cloudwatch.Alarm(
            self, 'PipelineErrorRateAlarm',
            alarm_name='Agartha-Pipeline-ErrorRate-High',
            alarm_description='Pipeline error rate exceeded 5% in 5-minute window',
            metric=error_metric,
            threshold=5.0,
            evaluation_periods=1,
            comparison_operator=cloudwatch.ComparisonOperator.GREATER_THAN_THRESHOLD,
            treat_missing_data=cloudwatch.TreatMissingData.NOT_BREACHING,
        )
        error_alarm.add_alarm_action(cw_actions.SnsAction(ops_topic))

        # DLQ Depth Alarm
        dlq_metric = cloudwatch.Metric(
            namespace='AWS/SQS',
            metric_name='ApproximateNumberOfMessagesVisible',
            dimensions_map={'QueueName': 'agartha-ingestion-dlq.fifo'},
            period=Duration.minutes(1),
            statistic='Sum',
        )
        dlq_alarm = cloudwatch.Alarm(
            self, 'DLQDepthAlarm',
            alarm_name='Agartha-DLQ-Messages',
            alarm_description='Messages in ingestion DLQ - items failed processing',
            metric=dlq_metric,
            threshold=0,
            evaluation_periods=1,
            comparison_operator=cloudwatch.ComparisonOperator.GREATER_THAN_THRESHOLD,
            treat_missing_data=cloudwatch.TreatMissingData.NOT_BREACHING,
        )
        dlq_alarm.add_alarm_action(cw_actions.SnsAction(ops_topic))

        CfnOutput(self, 'DashboardUrl',
                  value=f'https://console.aws.amazon.com/cloudwatch/home#dashboards:name=Agartha-Intelligence-Platform')
