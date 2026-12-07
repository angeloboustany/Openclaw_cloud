import boto3
import os
from typing import Optional

s3 = boto3.client('s3')

INTEL_ARCHIVE_BUCKET = os.environ.get('INTEL_ARCHIVE_BUCKET', 'agartha-intel-archive')
DOCUMENTS_BUCKET = os.environ.get('DOCUMENTS_BUCKET', 'agartha-documents')


def put_intel_item(key: str, body: bytes, content_type: str = 'application/json') -> str:
    s3.put_object(Bucket=INTEL_ARCHIVE_BUCKET, Key=key, Body=body, ContentType=content_type)
    return key


def get_intel_item(key: str) -> bytes:
    response = s3.get_object(Bucket=INTEL_ARCHIVE_BUCKET, Key=key)
    return response['Body'].read()


def put_document(key: str, body: bytes, content_type: str = 'application/octet-stream') -> str:
    s3.put_object(Bucket=DOCUMENTS_BUCKET, Key=key, Body=body, ContentType=content_type)
    return key


def generate_presigned_url(bucket: str, key: str, expiry: int = 3600) -> str:
    return s3.generate_presigned_url('get_object', Params={'Bucket': bucket, 'Key': key}, ExpiresIn=expiry)
