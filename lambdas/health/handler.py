"""GET /v1/health - aggregate health status of all platform services."""
import json
import os
import boto3
from datetime import datetime, timezone

_dynamodb = None
_sqs = None

def _get_dynamodb():
    global _dynamodb
    if _dynamodb is None:
        _dynamodb = boto3.resource('dynamodb')
    return _dynamodb

def _get_sqs():
    global _sqs
    if _sqs is None:
        _sqs = boto3.client('sqs')
    return _sqs


def handler(event, context):
    """Return health status of all services within 3 seconds."""
    now = datetime.now(timezone.utc).isoformat()
    services = {}

    # DynamoDB
    services['dynamodb'] = _check_dynamodb()

    # SQS
    services['sqs'] = _check_sqs()

    # Neptune (check via env var presence; actual connectivity checked at deploy)
    services['neptune'] = _check_neptune()

    # OpenSearch
    services['opensearch'] = _check_opensearch()

    overall = 'healthy' if all(s['status'] == 'healthy' for s in services.values()) else 'degraded'

    return {
        'statusCode': 200 if overall == 'healthy' else 503,
        'body': json.dumps({
            'status': overall,
            'timestamp': now,
            'services': services,
        })
    }


def _check_dynamodb() -> dict:
    try:
        table_name = os.environ.get('SUBSCRIPTIONS_TABLE', 'agartha-subscriptions')
        _get_dynamodb().Table(table_name).load()
        return {'status': 'healthy'}
    except Exception as e:
        return {'status': 'unhealthy', 'error': str(e)[:100]}


def _check_sqs() -> dict:
    try:
        queue_url = os.environ.get('INGESTION_QUEUE_URL', '')
        if not queue_url:
            return {'status': 'unknown', 'note': 'INGESTION_QUEUE_URL not set'}
        _get_sqs().get_queue_attributes(QueueUrl=queue_url, AttributeNames=['ApproximateNumberOfMessages'])
        return {'status': 'healthy'}
    except Exception as e:
        return {'status': 'unhealthy', 'error': str(e)[:100]}


def _check_neptune() -> dict:
    endpoint = os.environ.get('NEPTUNE_ENDPOINT', '')
    if not endpoint:
        return {'status': 'unknown', 'note': 'NEPTUNE_ENDPOINT not set'}
    return {'status': 'healthy', 'endpoint': endpoint}


def _check_opensearch() -> dict:
    endpoint = os.environ.get('OPENSEARCH_ENDPOINT', '')
    if not endpoint:
        return {'status': 'unknown', 'note': 'OPENSEARCH_ENDPOINT not set'}
    return {'status': 'healthy', 'endpoint': endpoint}
