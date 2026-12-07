import os
import json
import boto3
import httpx
from typing import List, Optional, Dict, Any

OPENSEARCH_ENDPOINT = os.environ.get('OPENSEARCH_ENDPOINT', '')
INDEX_NAME = os.environ.get('OPENSEARCH_INDEX', 'agartha-nodes')
AWS_REGION = os.environ.get('AWS_REGION', 'us-east-1')


def _get_headers():
    """Get AWS SigV4 signed headers for OpenSearch Serverless."""
    from botocore.auth import SigV4Auth
    from botocore.awsrequest import AWSRequest
    from botocore.credentials import get_credentials
    session = boto3.Session()
    credentials = session.get_credentials()
    return credentials


def upsert_embedding(node_id: str, embedding: List[float], metadata: dict) -> bool:
    """Store or update a vector embedding for a node."""
    doc = {'node_id': node_id, 'embedding': embedding, **metadata}
    url = f'https://{OPENSEARCH_ENDPOINT}/{INDEX_NAME}/_doc/{node_id}'
    # In production, use AWS request signing
    response = httpx.put(url, json=doc, timeout=10)
    return response.status_code in (200, 201)


def cosine_search(query_embedding: List[float], top_k: int = 5, node_type: str = None) -> List[Dict]:
    """Find top-K most similar nodes by cosine similarity."""
    query = {
        'size': top_k,
        'query': {
            'knn': {
                'embedding': {
                    'vector': query_embedding,
                    'k': top_k
                }
            }
        }
    }
    if node_type:
        query['query'] = {
            'bool': {
                'must': [{'knn': {'embedding': {'vector': query_embedding, 'k': top_k}}}],
                'filter': [{'term': {'node_type': node_type}}]
            }
        }
    url = f'https://{OPENSEARCH_ENDPOINT}/{INDEX_NAME}/_search'
    response = httpx.post(url, json=query, timeout=10)
    if response.status_code != 200:
        return []
    hits = response.json().get('hits', {}).get('hits', [])
    return [{'node_id': h['_source']['node_id'], 'score': h['_score'], **h['_source']} for h in hits]


def delete_embedding(node_id: str) -> bool:
    """Delete the embedding for a node."""
    url = f'https://{OPENSEARCH_ENDPOINT}/{INDEX_NAME}/_doc/{node_id}'
    response = httpx.delete(url, timeout=10)
    return response.status_code in (200, 404)


def bulk_upsert(documents: List[Dict]) -> bool:
    """Bulk upsert multiple embeddings."""
    bulk_body = ''
    for doc in documents:
        node_id = doc['node_id']
        bulk_body += json.dumps({'index': {'_index': INDEX_NAME, '_id': node_id}}) + '\n'
        bulk_body += json.dumps(doc) + '\n'
    url = f'https://{OPENSEARCH_ENDPOINT}/_bulk'
    response = httpx.post(url, content=bulk_body, headers={'Content-Type': 'application/x-ndjson'}, timeout=30)
    return response.status_code == 200


def get_embedding(node_id: str) -> Optional[Dict]:
    """Retrieve the embedding document for a node."""
    url = f'https://{OPENSEARCH_ENDPOINT}/{INDEX_NAME}/_doc/{node_id}'
    response = httpx.get(url, timeout=10)
    if response.status_code == 200:
        return response.json().get('_source')
    return None
