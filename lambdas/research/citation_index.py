"""Citation index helpers - every claim traceable to a source URL or document ID."""
import os
import boto3
from datetime import datetime, timezone

RESEARCH_TABLE = os.environ.get('RESEARCH_TABLE', 'agartha-module-registry')

_dynamodb = None
def _get_dynamodb():
    global _dynamodb
    if _dynamodb is None:
        _dynamodb = boto3.resource('dynamodb')
    return _dynamodb


def write_citation(query_id: str, claim: str, source_url: str, doc_id: str = None):
    """Record a citation linking a claim to its source."""
    try:
        table = _get_dynamodb().Table(RESEARCH_TABLE)
        table.put_item(Item={
            'module_pk': f'CITATION#{query_id}',
            'sk': f'CLAIM#{hash(claim) & 0xFFFFFFFF:08x}',
            'query_id': query_id,
            'claim_snippet': claim[:200],
            'source_url': source_url or '',
            'doc_id': doc_id or '',
            'created_at': datetime.now(timezone.utc).isoformat(),
        })
    except Exception as e:
        print(f'Error writing citation: {e}')


def get_citations(query_id: str) -> list:
    """Retrieve all citations for a research query."""
    try:
        table = _get_dynamodb().Table(RESEARCH_TABLE)
        from boto3.dynamodb.conditions import Key
        response = table.query(
            KeyConditionExpression=Key('module_pk').eq(f'CITATION#{query_id}')
        )
        return response.get('Items', [])
    except Exception as e:
        print(f'Error getting citations: {e}')
        return []
