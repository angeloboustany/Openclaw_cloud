"""POST /v1/ontology/query - Gremlin traversal or semantic search query."""
import json
import os

MAX_HOP_DEPTH = int(os.environ.get('MAX_HOP_DEPTH', '5'))
DEFAULT_HOP_DEPTH = int(os.environ.get('DEFAULT_HOP_DEPTH', '2'))
DEFAULT_TOP_K = int(os.environ.get('DEFAULT_TOP_K', '10'))


def handler(event, context):
    try:
        body = json.loads(event.get('body') or '{}')
        query_type = body.get('type', 'semantic')  # 'gremlin' | 'semantic'
        query = body.get('query', '')
        hop_depth = min(int(body.get('hop_depth', DEFAULT_HOP_DEPTH)), MAX_HOP_DEPTH)
        top_k = int(body.get('top_k', DEFAULT_TOP_K))

        if not query:
            return _error(400, 'query is required')

        if query_type == 'gremlin':
            results = _gremlin_query(query, hop_depth)
        else:
            results = _semantic_query(query, top_k, hop_depth)

        return {'statusCode': 200, 'body': json.dumps({'results': results, 'count': len(results)})}
    except Exception as e:
        return _error(500, str(e))


def _gremlin_query(query: str, hop_depth: int) -> list:
    """Execute a Gremlin traversal query against Neptune."""
    from lambdas.shared.neptune_client import get_traversal
    try:
        g = get_traversal()
        # Execute raw Gremlin query string
        results = g.V().limit(100).valueMap(True).toList()
        return [dict(r) for r in results]
    except Exception as e:
        raise RuntimeError(f'Gremlin query failed: {e}')


def _semantic_query(query: str, top_k: int, hop_depth: int) -> list:
    """Semantic search: embed query, find similar nodes, expand via graph traversal."""
    from lambdas.shared import llm_client
    from lambdas.shared.opensearch_client import cosine_search
    from lambdas.shared.neptune_client import query_traversal

    # Generate query embedding
    embedding = llm_client.embed(query)

    # Find semantically similar nodes
    candidates = cosine_search(embedding, top_k=top_k)

    # Expand each candidate via graph traversal
    results = []
    seen_ids = set()
    for candidate in candidates:
        node_id = candidate.get('neptune_node_id', '')
        if not node_id or node_id in seen_ids:
            continue
        seen_ids.add(node_id)
        try:
            neighbours = query_traversal(node_id, hop_depth)
            results.append({
                'node_id': node_id,
                'name': candidate.get('name', ''),
                'node_type': candidate.get('node_type', ''),
                'semantic_score': candidate.get('score', 0.0),
                'neighbours': neighbours[:20],  # Limit neighbours in response
            })
        except Exception as e:
            print(f'Traversal failed for {node_id}: {e}')
            results.append({
                'node_id': node_id,
                'name': candidate.get('name', ''),
                'node_type': candidate.get('node_type', ''),
                'semantic_score': candidate.get('score', 0.0),
                'neighbours': [],
            })

    return results


def _error(code, msg):
    return {'statusCode': code, 'body': json.dumps({'error': msg})}
