"""GET /v1/alerts - list alerts with optional status/since filters."""
import json
import os
import boto3

ALERTS_TABLE = os.environ.get('ALERTS_TABLE', 'agartha-alerts')


def handler(event, context):
    try:
        params = event.get('queryStringParameters') or {}
        status_filter = params.get('status')
        since = params.get('since')

        table = boto3.resource('dynamodb').Table(ALERTS_TABLE)
        filter_expr = 'sk = :sk AND begins_with(alert_pk, :prefix)'
        expr_values = {':sk': 'METADATA', ':prefix': 'ALERT#'}

        if status_filter:
            filter_expr += ' AND #status = :status'
            expr_values[':status'] = status_filter

        response = table.scan(
            FilterExpression=filter_expr,
            ExpressionAttributeValues=expr_values,
            ExpressionAttributeNames={'#status': 'status'} if status_filter else {}
        )
        items = response.get('Items', [])

        if since:
            items = [i for i in items if i.get('created_at', '') >= since]

        items.sort(key=lambda x: x.get('created_at', ''), reverse=True)
        return {'statusCode': 200, 'body': json.dumps({'alerts': items[:100], 'count': len(items)})}
    except Exception as e:
        return {'statusCode': 500, 'body': json.dumps({'error': str(e)})}
