"""
S3 Writer Lambda - SQS-triggered.
Writes filtered intel items to S3 archive, then forwards to Extractor queue.
Only items that passed the filter reach this Lambda.
"""
import json
import os
import uuid
import boto3
from datetime import datetime, timezone

INTEL_ARCHIVE_BUCKET = os.environ.get('INTEL_ARCHIVE_BUCKET', 'agartha-intel-archive')
EXTRACTOR_QUEUE_URL = os.environ.get('EXTRACTOR_QUEUE_URL', '')

s3 = None
sqs = None

def _get_s3():
    global s3
    if s3 is None:
        s3 = boto3.client('s3')
    return s3

def _get_sqs():
    global sqs
    if sqs is None:
        sqs = boto3.client('sqs')
    return sqs


def handler(event, context):
    results = {'processed': 0, 'written': 0, 'errors': 0}

    for record in event.get('Records', []):
        try:
            item_data = json.loads(record['body'])
            s3_key = _write_to_s3(item_data)
            item_data['s3_key'] = s3_key
            _forward_to_extractor(item_data)
            results['processed'] += 1
            results['written'] += 1
        except Exception as e:
            print(f'Error in S3 writer: {e}')
            results['errors'] += 1
            raise  # Re-raise so SQS retries

    return results


def _write_to_s3(item_data: dict) -> str:
    """Write raw item JSON to S3. Returns the S3 key."""
    feed_id = item_data.get('feed_id', 'unknown')
    item_id = item_data.get('item_id') or str(uuid.uuid4())
    now = datetime.now(timezone.utc)

    s3_key = f"{feed_id}/{now.year}/{now.month:02d}/{now.day:02d}/{item_id}.json"

    _get_s3().put_object(
        Bucket=INTEL_ARCHIVE_BUCKET,
        Key=s3_key,
        Body=json.dumps(item_data, ensure_ascii=False).encode('utf-8'),
        ContentType='application/json',
    )
    return s3_key


def _forward_to_extractor(item_data: dict):
    """Forward enriched item to the Extractor SQS queue."""
    feed_id = item_data.get('feed_id', 'unknown')
    content_hash = item_data.get('content_hash', str(uuid.uuid4()))
    _get_sqs().send_message(
        QueueUrl=EXTRACTOR_QUEUE_URL,
        MessageBody=json.dumps(item_data),
        MessageGroupId=feed_id,
        MessageDeduplicationId=f's3written-{content_hash}',
    )
