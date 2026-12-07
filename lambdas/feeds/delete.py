"""DELETE /v1/feeds/{id} - remove a feed."""
import json
import os
from lambdas.shared.dynamo_client import get_item, update_item

TABLE = os.environ.get('FEEDS_TABLE', 'agartha-feeds')


def handler(event, context):
    try:
        feed_id = (event.get('pathParameters') or {}).get('id')
        if not feed_id:
            return _error(400, 'feed id is required')

        pk = f'FEED#{feed_id}'
        existing = get_item(TABLE, {'feed_pk': pk, 'sk': 'METADATA'})
        if not existing:
            return _error(404, 'Feed not found')

        # Soft disable rather than hard delete to preserve metrics history
        update_item(
            TABLE,
            {'feed_pk': pk, 'sk': 'METADATA'},
            'SET enabled = :disabled',
            {':disabled': False}
        )
        return {'statusCode': 204, 'body': ''}
    except Exception as e:
        return _error(500, str(e))


def _error(code, msg):
    return {'statusCode': code, 'body': json.dumps({'error': msg})}
