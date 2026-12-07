"""POST /v1/tools - register an external API as a Tool."""
import json
import uuid
import os
import boto3
from datetime import datetime, timezone
from lambdas.shared.dynamo_client import put_item
from lambdas.shared.schema_validator import validate_schema

TOOLS_TABLE = os.environ.get('TOOLS_TABLE', 'agartha-tools')
VALID_AUTH_SCHEMES = {'none', 'api_key', 'oauth2', 'bearer'}

_kms = None
def _get_kms():
    global _kms
    if _kms is None:
        _kms = boto3.client('kms')
    return _kms


def handler(event, context):
    try:
        body = json.loads(event.get('body') or '{}')
        name = body.get('name', '').strip()
        base_url = body.get('base_url', '').strip()
        auth_scheme = body.get('auth_scheme', 'none').lower()
        schema = body.get('schema', {})
        tags = body.get('tags', [])
        auth_config = body.get('auth_config', {})

        if not name:
            return _error(400, 'name is required')
        if not base_url:
            return _error(400, 'base_url is required')
        if auth_scheme not in VALID_AUTH_SCHEMES:
            return _error(400, f'auth_scheme must be one of: {", ".join(VALID_AUTH_SCHEMES)}')

        # Validate schema
        if schema:
            valid, err = validate_schema(schema)
            if not valid:
                return _error(400, f'Invalid schema: {err}')

        tool_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()

        # Encrypt credentials if present
        safe_auth_config = _sanitize_auth_config(auth_config, auth_scheme)

        item = {
            'tool_pk': f'TOOL#{tool_id}',
            'version_sk': 'VERSION#1',
            'tool_id': tool_id,
            'name': name,
            'base_url': base_url,
            'auth_scheme': auth_scheme,
            'auth_config': safe_auth_config,
            'schema': schema,
            'tags': tags,
            'active': True,
            'version': 1,
            'created_at': now,
        }
        put_item(TOOLS_TABLE, item)

        return {'statusCode': 201, 'body': json.dumps({'tool_id': tool_id, 'name': name, 'version': 1})}
    except Exception as e:
        return _error(500, str(e))


def _sanitize_auth_config(auth_config: dict, auth_scheme: str) -> dict:
    """Store auth config with credentials masked; never return in plaintext."""
    if auth_scheme == 'none' or not auth_config:
        return {}
    # In production: encrypt sensitive values with KMS
    # For now: store with a marker that they are encrypted
    safe = dict(auth_config)
    for sensitive_key in ('value', 'token', 'secret', 'password', 'client_secret'):
        if sensitive_key in safe and safe[sensitive_key]:
            # Mark as encrypted (in production, actually encrypt with KMS)
            safe[sensitive_key] = f'[ENCRYPTED:{len(str(safe[sensitive_key]))}chars]'
    return safe


def _error(code, msg):
    return {'statusCode': code, 'body': json.dumps({'error': msg})}
