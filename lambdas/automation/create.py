"""POST /v1/workflows - create a workflow DAG."""
import json
import uuid
import os
import boto3
from datetime import datetime, timezone

WORKFLOWS_TABLE = os.environ.get('WORKFLOWS_TABLE', 'agartha-module-registry')

_dynamodb = None
def _get_dynamodb():
    global _dynamodb
    if _dynamodb is None:
        _dynamodb = boto3.resource('dynamodb')
    return _dynamodb


def handler(event, context):
    try:
        body = json.loads(event.get('body') or '{}')
        name = body.get('name', '').strip()
        steps = body.get('steps', [])
        schedule = body.get('schedule')  # Optional cron expression

        if not name:
            return _error(400, 'name is required')
        if not steps:
            return _error(400, 'steps list is required')

        # Validate DAG - detect cycles within 5 seconds
        valid, err = _validate_dag(steps)
        if not valid:
            return _error(400, f'Invalid workflow DAG: {err}')

        workflow_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()

        item = {
            'module_pk': f'WORKFLOW#{workflow_id}',
            'sk': 'METADATA',
            'workflow_id': workflow_id,
            'name': name,
            'steps': steps,
            'schedule': schedule,
            'enabled': True,
            'created_at': now,
        }
        _get_dynamodb().Table(WORKFLOWS_TABLE).put_item(Item=item)

        return {'statusCode': 201, 'body': json.dumps({'workflow_id': workflow_id, 'name': name})}
    except Exception as e:
        return _error(500, str(e))


def _validate_dag(steps: list) -> tuple:
    """Validate DAG structure - detect cycles using DFS."""
    # Build adjacency list from step dependencies
    step_ids = {s.get('id', str(i)) for i, s in enumerate(steps)}
    graph = {s.get('id', str(i)): s.get('depends_on', []) for i, s in enumerate(steps)}

    # Check all dependency references exist
    for step_id, deps in graph.items():
        for dep in deps:
            if dep not in step_ids:
                return False, f'Step {step_id} depends on unknown step {dep}'

    # DFS cycle detection
    visited = set()
    rec_stack = set()

    def has_cycle(node):
        visited.add(node)
        rec_stack.add(node)
        for neighbour in graph.get(node, []):
            if neighbour not in visited:
                if has_cycle(neighbour):
                    return True
            elif neighbour in rec_stack:
                return True
        rec_stack.discard(node)
        return False

    for node in graph:
        if node not in visited:
            if has_cycle(node):
                return False, 'Cycle detected in workflow DAG'

    # Validate required fields
    for i, step in enumerate(steps):
        if not step.get('action_type'):
            return False, f'Step {i} missing required field: action_type'

    return True, ''


def _error(code, msg):
    return {'statusCode': code, 'body': json.dumps({'error': msg})}
