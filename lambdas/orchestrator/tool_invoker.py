"""Tool invoker - retrieves Tool definition and executes HTTP call."""
import json
import os
import boto3
import httpx
from datetime import datetime, timezone

TOOLS_TABLE = os.environ.get('TOOLS_TABLE', 'agartha-tools')
DEFAULT_TIMEOUT = int(os.environ.get('TOOL_DEFAULT_TIMEOUT', '30'))
MAX_TIMEOUT = 120

_dynamodb = None

def _get_dynamodb():
    global _dynamodb
    if _dynamodb is None:
        _dynamodb = boto3.resource('dynamodb')
    return _dynamodb


def invoke_tool(tool_id: str, inputs: dict, timeout: int = DEFAULT_TIMEOUT) -> dict:
    """Retrieve tool definition and execute the HTTP call."""
    if not tool_id:
        raise ValueError('tool_id is required')

    timeout = min(timeout, MAX_TIMEOUT)
    tool = _load_tool(tool_id)
    if not tool:
        raise ValueError(f'Tool {tool_id} not found')
    if not tool.get('active', False):
        raise ValueError(f'Tool {tool_id} is inactive')

    base_url = tool.get('url', '')
    auth_scheme = tool.get('auth_scheme', 'none')
    headers = _build_headers(tool, auth_scheme)

    try:
        response = httpx.post(
            base_url,
            json=inputs,
            headers=headers,
            timeout=float(timeout),
        )
        if response.status_code >= 400:
            raise RuntimeError(f'Tool returned HTTP {response.status_code}: {response.text[:200]}')
        return response.json()
    except httpx.TimeoutException:
        raise RuntimeError(f'Tool {tool_id} timed out after {timeout}s')


def _load_tool(tool_id: str) -> dict:
    """Load tool definition from DynamoDB."""
    table = _get_dynamodb().Table(TOOLS_TABLE)
    response = table.query(
        KeyConditionExpression='tool_pk = :pk',
        ExpressionAttributeValues={':pk': f'TOOL#{tool_id}'},
        ScanIndexForward=False,
        Limit=1
    )
    items = response.get('Items', [])
    return items[0] if items else None


def _build_headers(tool: dict, auth_scheme: str) -> dict:
    """Build HTTP headers based on auth scheme."""
    headers = {'Content-Type': 'application/json'}
    auth_config = tool.get('auth_config', {})

    if auth_scheme == 'api_key':
        key_header = auth_config.get('header', 'X-API-Key')
        # In production, decrypt from KMS
        headers[key_header] = auth_config.get('value', '')
    elif auth_scheme == 'bearer':
        headers['Authorization'] = f"Bearer {auth_config.get('token', '')}"

    return headers
