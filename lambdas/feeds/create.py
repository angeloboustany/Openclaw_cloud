"""POST /v1/feeds - register a new Intel_Feed."""
import json
import uuid
import os
from datetime import datetime, timezone
from lambdas.shared.dynamo_client import put_item

TABLE = os.environ.get('FEEDS_TABLE', 'agartha-feeds')
VALID_SOURCE_TYPES = ('rss', 'atom', 'rest', 'webhook')
MIN_POLL_INTERVAL = 60  # seconds


def handler(event, context):
    try:
        body = json.loads(event.get('body') or '{}')
        name = body.get('name', '').strip()
        source_type = body.get('source_type', '').lower().strip()
        url = body.get('url', '').strip()
        poll_interval = int(body.get('poll_interval', 300))
        auth_config = body.get('auth_config', {})
        field_mapping = body.get('field_mapping', {})  # for REST/webhook: maps source fields to normalized fields
        tags = body.get('tags', [])

        if not name:
            return _error(400, 'name is required')
        if source_type not in VALID_SOURCE_TYPES:
            return _error(400, f'source_type must be one of: {", ".join(VALID_SOURCE_TYPES)}')
        if source_type != 'webhook' and not url:
            return _error(400, 'url is required for rss/atom/rest feeds')
        if source_type != 'webhook' and poll_interval < MIN_POLL_INTERVAL:
            return _error(400, f'poll_interval must be at least {MIN_POLL_INTERVAL} seconds')

        feed_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()

        item = {
            'feed_pk': f'FEED#{feed_id}',
            'sk': 'METADATA',
            'feed_id': feed_id,
            'name': name,
            'source_type': source_type,
            'url': url,
            'poll_interval': poll_interval,
            'auth_config': auth_config,
            'field_mapping': field_mapping,
            'tags': tags,
            'enabled': True,
            'created_at': now,
            'metrics': {
                'received': 0,
                'stored': 0,
                'discarded': 0,
                'dedup_count': 0,
            }
        }
        put_item(TABLE, item)

        return {'statusCode': 201, 'body': json.dumps({'feed_id': feed_id, 'name': name})}
    except Exception as e:
        return _error(500, str(e))


def _error(code, msg):
    return {'statusCode': code, 'body': json.dumps({'error': msg})}
