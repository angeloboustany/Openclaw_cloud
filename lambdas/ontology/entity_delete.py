"""DELETE /v1/ontology/entity/{id} - remove entity, edges, and embedding."""
import json
import os


def handler(event, context):
    try:
        entity_id = (event.get('pathParameters') or {}).get('id')
        if not entity_id:
            return _error(400, 'entity id is required')

        from lambdas.shared.neptune_client import get_traversal, delete_node
        from lambdas.shared.opensearch_client import delete_embedding

        g = get_traversal()
        if not g.V(entity_id).hasNext():
            return _error(404, 'Entity not found')

        # Delete from Neptune (node + all incident edges)
        delete_node(entity_id)

        # Delete embedding from OpenSearch
        delete_embedding(entity_id)

        return {'statusCode': 200, 'body': json.dumps({'deleted': True, 'entity_id': entity_id})}
    except Exception as e:
        return _error(500, str(e))


def _error(code, msg):
    return {'statusCode': code, 'body': json.dumps({'error': msg})}
