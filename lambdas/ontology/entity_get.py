"""GET /v1/ontology/entity/{id} - entity detail + neighbours."""
import json
import os

DEFAULT_HOP_DEPTH = int(os.environ.get('DEFAULT_HOP_DEPTH', '2'))


def handler(event, context):
    try:
        entity_id = (event.get('pathParameters') or {}).get('id')
        if not entity_id:
            return _error(400, 'entity id is required')

        params = event.get('queryStringParameters') or {}
        hop_depth = min(int(params.get('hop_depth', DEFAULT_HOP_DEPTH)), 5)

        from lambdas.shared.neptune_client import get_traversal, get_neighbours
        g = get_traversal()

        if not g.V(entity_id).hasNext():
            return _error(404, 'Entity not found')

        # Get entity properties
        props = g.V(entity_id).valueMap(True).next()
        neighbours = get_neighbours(entity_id, hop_depth)

        return {
            'statusCode': 200,
            'body': json.dumps({
                'entity': dict(props),
                'neighbours': neighbours,
                'neighbour_count': len(neighbours),
            })
        }
    except Exception as e:
        return _error(500, str(e))


def _error(code, msg):
    return {'statusCode': code, 'body': json.dumps({'error': msg})}
