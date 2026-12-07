"""POST /v1/ontology/sparql - SPARQL query against RDF projection (if enabled)."""
import json
import os

SPARQL_ENABLED = os.environ.get('SPARQL_ENABLED', 'false').lower() == 'true'


def handler(event, context):
    if not SPARQL_ENABLED:
        return {'statusCode': 501, 'body': json.dumps({'error': 'SPARQL support is not enabled'})}

    try:
        body = json.loads(event.get('body') or '{}')
        query = body.get('query', '').strip()
        if not query:
            return _error(400, 'query is required')

        from lambdas.shared.neptune_client import get_connection
        import httpx

        endpoint = os.environ.get('NEPTUNE_ENDPOINT', 'localhost')
        port = os.environ.get('NEPTUNE_PORT', '8182')
        url = f'https://{endpoint}:{port}/sparql'

        response = httpx.post(
            url,
            data={'query': query},
            headers={'Accept': 'application/sparql-results+json'},
            timeout=30.0,
            verify=False,
        )
        response.raise_for_status()
        return {'statusCode': 200, 'body': response.text}
    except Exception as e:
        return _error(500, str(e))


def _error(code, msg):
    return {'statusCode': code, 'body': json.dumps({'error': msg})}
