"""POST /v1/research/query - submit a research query, synthesize with citations."""
import json
import uuid
import os
import boto3
import httpx
from datetime import datetime, timezone
from lambdas.shared import llm_client
from lambdas.research.citation_index import write_citation

RESEARCH_TABLE = os.environ.get('RESEARCH_TABLE', 'agartha-module-registry')
SEARCH_API_URL = os.environ.get('SEARCH_API_URL', '')
SEARCH_API_KEY = os.environ.get('SEARCH_API_KEY', '')
MAX_RETRIES = 1

_dynamodb = None
def _get_dynamodb():
    global _dynamodb
    if _dynamodb is None:
        _dynamodb = boto3.resource('dynamodb')
    return _dynamodb


def handler(event, context):
    try:
        body = json.loads(event.get('body') or '{}')
        query_text = body.get('query', '').strip()
        if not query_text:
            return _error(400, 'query is required')

        query_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()

        # Step 1: Search external provider
        search_results, search_error = _search_with_retry(query_text)

        # Step 2: Synthesize response with LLM
        synthesis = _synthesize(query_text, search_results)

        # Step 3: Write citations
        for result in search_results:
            write_citation(query_id, result.get('snippet', ''), result.get('url', ''))

        # Step 4: Store query history
        _store_query(query_id, query_text, synthesis, search_results, now)

        response_body = {
            'query_id': query_id,
            'query': query_text,
            'synthesis': synthesis,
            'sources': [{'url': r.get('url'), 'title': r.get('title')} for r in search_results],
            'queried_at': now,
        }
        if search_error:
            response_body['warning'] = f'Search provider error: {search_error}'

        return {'statusCode': 200, 'body': json.dumps(response_body)}
    except Exception as e:
        return _error(500, str(e))


def _search_with_retry(query: str) -> tuple:
    """Search external provider with one retry on failure."""
    if not SEARCH_API_URL:
        return [], 'No search provider configured'

    for attempt in range(MAX_RETRIES + 1):
        try:
            response = httpx.get(
                SEARCH_API_URL,
                params={'q': query, 'key': SEARCH_API_KEY},
                timeout=10.0,
            )
            response.raise_for_status()
            data = response.json()
            results = data.get('results', data.get('items', []))
            return results[:10], None
        except Exception as e:
            if attempt == MAX_RETRIES:
                return [], str(e)

    return [], 'Search failed'


def _synthesize(query: str, results: list) -> str:
    """Use LLM to synthesize a response from search results."""
    if not results:
        return f'No search results found for: {query}'

    context = '\n'.join([
        f"[{i+1}] {r.get('title', '')}: {r.get('snippet', r.get('description', ''))}"
        for i, r in enumerate(results[:5])
    ])

    prompt = f"""Based on the following search results, provide a concise, factual answer to: "{query}"

Search results:
{context}

Provide a synthesis that cites sources using [1], [2], etc. notation."""

    try:
        return llm_client.complete(prompt, max_tokens=800)
    except Exception as e:
        return f'Synthesis failed: {e}. Raw results available in sources.'


def _store_query(query_id, query_text, synthesis, results, timestamp):
    """Store query in research history."""
    try:
        table = _get_dynamodb().Table(RESEARCH_TABLE)
        ts = timestamp.replace(':', '').replace('-', '').replace('.', '')[:15]
        table.put_item(Item={
            'module_pk': 'RESEARCH#history',
            'sk': f'QUERY#{ts}#{query_id[:8]}',
            'query_id': query_id,
            'query': query_text,
            'synthesis': synthesis[:1000],
            'source_count': len(results),
            'queried_at': timestamp,
        })
    except Exception as e:
        print(f'Error storing query: {e}')


def _error(code, msg):
    return {'statusCode': code, 'body': json.dumps({'error': msg})}
