"""Multi-turn session context for Dev Assistant - maintains up to 20 prior turns."""
import os
import boto3
from datetime import datetime, timezone

SESSION_TABLE = os.environ.get('SESSION_TABLE', 'agartha-session-memory')
MAX_TURNS = 20

_dynamodb = None
def _get_dynamodb():
    global _dynamodb
    if _dynamodb is None:
        _dynamodb = boto3.resource('dynamodb')
    return _dynamodb


def get_session_context(user_id: str) -> list:
    """Retrieve recent conversation turns for a user session."""
    try:
        table = _get_dynamodb().Table(SESSION_TABLE)
        from boto3.dynamodb.conditions import Key
        response = table.query(
            KeyConditionExpression=Key('session_pk').eq(f'SESSION#{user_id}'),
            ScanIndexForward=False,
            Limit=MAX_TURNS
        )
        turns = response.get('Items', [])
        return list(reversed(turns))  # Return in chronological order
    except Exception as e:
        print(f'Error getting session context: {e}')
        return []


def add_turn(user_id: str, role: str, content: str):
    """Add a conversation turn to the session."""
    try:
        table = _get_dynamodb().Table(SESSION_TABLE)
        now = datetime.now(timezone.utc)
        ts = now.isoformat().replace(':', '').replace('-', '').replace('.', '')[:15]
        table.put_item(Item={
            'session_pk': f'SESSION#{user_id}',
            'sk': f'TURN#{ts}',
            'role': role,
            'content': content[:2000],
            'created_at': now.isoformat(),
            'ttl': int(now.timestamp()) + 86400 * 7,  # 7 day TTL
        })
    except Exception as e:
        print(f'Error adding turn: {e}')


def get_project_context(user_id: str, query: str) -> str:
    """Retrieve relevant project context from Ontology_Store."""
    try:
        from lambdas.shared import llm_client
        from lambdas.shared.opensearch_client import cosine_search
        embedding = llm_client.embed(query)
        results = cosine_search(embedding, top_k=3, node_type='document_chunk')
        if not results:
            return ''
        snippets = [r.get('text_snippet', '') for r in results if r.get('text_snippet')]
        return '\n'.join(snippets[:3])
    except Exception as e:
        print(f'Error getting project context: {e}')
        return ''
