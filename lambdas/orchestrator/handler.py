"""
Orchestrator Lambda - decomposes compound requests into sub-task DAGs,
routes to backend services, aggregates results.
Enforces max execution depth of 10.
"""
import json
import os
import uuid
import boto3
from datetime import datetime, timezone, timedelta

TASKS_TABLE = os.environ.get('ORCHESTRATOR_TASKS_TABLE', 'agartha-orchestrator-tasks')
MAX_DEPTH = 10
TASK_TTL_HOURS = 24

_dynamodb = None

def _get_dynamodb():
    global _dynamodb
    if _dynamodb is None:
        _dynamodb = boto3.resource('dynamodb')
    return _dynamodb


def handler(event, context):
    """Main orchestrator entry point for compound requests."""
    try:
        body = json.loads(event.get('body') or '{}')
        request_type = body.get('type', 'compound')
        payload = body.get('payload', {})
        depth = int(body.get('_depth', 0))

        if depth >= MAX_DEPTH:
            return _error(400, f'Maximum execution depth of {MAX_DEPTH} reached')

        request_id = str(uuid.uuid4())

        if request_type == 'ontology_query':
            result = _route_ontology_query(payload)
        elif request_type == 'intel_recent':
            result = _route_intel_recent(payload)
        elif request_type == 'alert_list':
            result = _route_alert_list(payload)
        elif request_type == 'playbook_run':
            result = _route_playbook_run(payload)
        elif request_type == 'compound':
            result = _handle_compound(request_id, payload, depth)
        else:
            return _error(400, f'Unknown request type: {request_type}')

        return {'statusCode': 200, 'body': json.dumps({'request_id': request_id, 'result': result})}
    except Exception as e:
        return _error(500, str(e))


def _handle_compound(request_id: str, payload: dict, depth: int) -> dict:
    """Decompose a compound request into sub-tasks and execute them."""
    sub_tasks = payload.get('tasks', [])
    if not sub_tasks:
        return {'message': 'No sub-tasks defined'}

    results = {}
    errors = {}

    # Store task graph
    _store_task_graph(request_id, sub_tasks)

    for task in sub_tasks:
        task_id = task.get('id', str(uuid.uuid4()))
        task_type = task.get('type', '')
        task_payload = task.get('payload', {})

        _update_task_status(request_id, task_id, 'in_progress')
        try:
            result = _execute_sub_task(task_type, task_payload, depth + 1)
            results[task_id] = result
            _update_task_status(request_id, task_id, 'complete')
        except Exception as e:
            errors[task_id] = str(e)
            _update_task_status(request_id, task_id, 'failed')

    return {'results': results, 'errors': errors, 'request_id': request_id}


def _execute_sub_task(task_type: str, payload: dict, depth: int) -> dict:
    """Route a sub-task to the appropriate service."""
    if task_type == 'ontology_query':
        return _route_ontology_query(payload)
    elif task_type == 'intel_recent':
        return _route_intel_recent(payload)
    elif task_type == 'tool_invoke':
        from lambdas.orchestrator.tool_invoker import invoke_tool
        return invoke_tool(payload.get('tool_id', ''), payload.get('inputs', {}))
    elif task_type == 'skill_invoke':
        from lambdas.orchestrator.skill_resolver import resolve_and_execute
        return resolve_and_execute(payload.get('skill_id', ''), payload.get('version', ''), payload.get('inputs', {}))
    else:
        raise ValueError(f'Unknown sub-task type: {task_type}')


def _route_ontology_query(payload: dict) -> dict:
    """Route to ontology query handler."""
    from lambdas.ontology.query import handler as ontology_handler
    event = {'body': json.dumps(payload)}
    response = ontology_handler(event, {})
    return json.loads(response.get('body', '{}'))


def _route_intel_recent(payload: dict) -> dict:
    """Route to recent intel handler."""
    import boto3
    dynamodb = boto3.resource('dynamodb')
    table = dynamodb.Table(os.environ.get('INTEL_ITEMS_TABLE', 'agartha-intel-items'))
    response = table.scan(Limit=20)
    return {'items': response.get('Items', [])}


def _route_alert_list(payload: dict) -> dict:
    """Route to alert list handler."""
    from lambdas.alerts.list import handler as alert_handler
    response = alert_handler({'queryStringParameters': payload}, {})
    return json.loads(response.get('body', '{}'))


def _route_playbook_run(payload: dict) -> dict:
    """Route to playbook run handler."""
    playbook_id = payload.get('playbook_id', '')
    return {'status': 'queued', 'playbook_id': playbook_id}


def _store_task_graph(request_id: str, tasks: list):
    """Store the task graph in DynamoDB."""
    try:
        table = _get_dynamodb().Table(TASKS_TABLE)
        now = datetime.now(timezone.utc)
        ttl = int((now + timedelta(hours=TASK_TTL_HOURS)).timestamp())
        for task in tasks:
            task_id = task.get('id', str(uuid.uuid4()))
            table.put_item(Item={
                'task_pk': f'TASK#{request_id}',
                'subtask_sk': f'SUBTASK#{task_id}',
                'task_id': task_id,
                'request_id': request_id,
                'task_type': task.get('type', ''),
                'status': 'pending',
                'created_at': now.isoformat(),
                'ttl': ttl,
            })
    except Exception as e:
        print(f'Error storing task graph: {e}')


def _update_task_status(request_id: str, task_id: str, status: str):
    """Update a task's status in DynamoDB."""
    try:
        table = _get_dynamodb().Table(TASKS_TABLE)
        table.update_item(
            Key={'task_pk': f'TASK#{request_id}', 'subtask_sk': f'SUBTASK#{task_id}'},
            UpdateExpression='SET #status = :status, updated_at = :now',
            ExpressionAttributeNames={'#status': 'status'},
            ExpressionAttributeValues={
                ':status': status,
                ':now': datetime.now(timezone.utc).isoformat(),
            }
        )
    except Exception as e:
        print(f'Error updating task status: {e}')


def _error(code, msg):
    return {'statusCode': code, 'body': json.dumps({'error': msg})}
