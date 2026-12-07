"""
Workflow executor - executes DAG steps in dependency order with retry logic.
Emits execution summary event on completion/failure.
"""
import json
import uuid
import os
import time
import boto3
from datetime import datetime, timezone
from typing import Tuple

WORKFLOWS_TABLE = os.environ.get('WORKFLOWS_TABLE', 'agartha-module-registry')
EVENTBRIDGE_BUS = os.environ.get('EVENTBRIDGE_BUS', 'agartha-pipeline')
MAX_RETRIES = 3

_dynamodb = None
_events = None

def _get_dynamodb():
    global _dynamodb
    if _dynamodb is None:
        _dynamodb = boto3.resource('dynamodb')
    return _dynamodb

def _get_events():
    global _events
    if _events is None:
        _events = boto3.client('events')
    return _events


def execute_workflow(workflow: dict, inputs: dict) -> Tuple[str, dict]:
    """Execute a workflow DAG. Returns (execution_id, result)."""
    execution_id = str(uuid.uuid4())
    workflow_id = workflow.get('workflow_id', '')
    steps = workflow.get('steps', [])
    start_time = datetime.now(timezone.utc).isoformat()

    # Build execution order from DAG (topological sort)
    ordered_steps = _topological_sort(steps)
    step_outputs = dict(inputs)
    step_statuses = {}
    overall_status = 'completed'
    error_messages = []

    for step in ordered_steps:
        step_id = step.get('id', str(uuid.uuid4()))
        action_type = step.get('action_type', '')

        # Check all dependencies completed
        deps = step.get('depends_on', [])
        if any(step_statuses.get(d) == 'failed' for d in deps):
            step_statuses[step_id] = 'skipped'
            continue

        # Execute with retry
        success, output, error = _execute_step_with_retry(step, step_outputs)
        if success:
            step_statuses[step_id] = 'completed'
            if isinstance(output, dict):
                step_outputs.update(output)
        else:
            step_statuses[step_id] = 'failed'
            overall_status = 'failed'
            error_messages.append(f'Step {step_id}: {error}')

    end_time = datetime.now(timezone.utc).isoformat()

    # Write execution record
    _write_execution(workflow_id, execution_id, start_time, end_time,
                     step_statuses, overall_status, error_messages)

    # Emit execution summary event
    _emit_summary(workflow_id, execution_id, start_time, end_time,
                  step_statuses, overall_status, error_messages)

    return execution_id, {
        'status': overall_status,
        'execution_id': execution_id,
        'step_statuses': step_statuses,
        'errors': error_messages,
    }


def _execute_step_with_retry(step: dict, context: dict) -> tuple:
    """Execute a step with up to MAX_RETRIES retries and exponential backoff."""
    action_type = step.get('action_type', '')
    params = step.get('params', {})
    merged_inputs = {**context, **params}

    for attempt in range(MAX_RETRIES + 1):
        try:
            output = _execute_step(action_type, merged_inputs)
            return True, output, None
        except Exception as e:
            if attempt < MAX_RETRIES:
                time.sleep(2 ** attempt)
            else:
                return False, None, str(e)

    return False, None, 'Max retries exceeded'


def _execute_step(action_type: str, inputs: dict) -> dict:
    """Execute a single workflow step."""
    if action_type == 'http_request':
        import httpx
        method = inputs.get('method', 'GET').upper()
        url = inputs.get('url', '')
        response = httpx.request(method, url, json=inputs.get('body'), timeout=30.0)
        response.raise_for_status()
        return response.json() if response.content else {}

    elif action_type == 'research_query':
        from lambdas.research.query import handler as research_handler
        result = research_handler({'body': json.dumps({'query': inputs.get('query', '')})}, {})
        return json.loads(result.get('body', '{}'))

    elif action_type == 'ontology_query':
        from lambdas.ontology.query import handler as ontology_handler
        result = ontology_handler({'body': json.dumps(inputs)}, {})
        return json.loads(result.get('body', '{}'))

    elif action_type == 'dev_generate':
        from lambdas.dev.generate import handler as dev_handler
        result = dev_handler({'body': json.dumps(inputs), 'requestContext': {}}, {})
        return json.loads(result.get('body', '{}'))

    elif action_type == 'conditional':
        condition = inputs.get('condition', '')
        true_value = inputs.get('true_value', True)
        false_value = inputs.get('false_value', False)
        result = eval(condition, {'__builtins__': {}}, inputs)  # Safe eval with no builtins
        return {'result': true_value if result else false_value}

    elif action_type == 'playbook_invoke':
        return {'status': 'playbook_queued', 'playbook_id': inputs.get('playbook_id', '')}

    else:
        raise ValueError(f'Unknown action type: {action_type}')


def _topological_sort(steps: list) -> list:
    """Return steps in topological order (dependencies first)."""
    step_map = {s.get('id', str(i)): s for i, s in enumerate(steps)}
    visited = set()
    result = []

    def visit(step_id):
        if step_id in visited:
            return
        visited.add(step_id)
        step = step_map.get(step_id, {})
        for dep in step.get('depends_on', []):
            visit(dep)
        result.append(step)

    for step in steps:
        visit(step.get('id', ''))

    return result


def _write_execution(workflow_id, execution_id, start_time, end_time,
                     step_statuses, status, errors):
    """Write execution record to DynamoDB."""
    try:
        table = _get_dynamodb().Table(WORKFLOWS_TABLE)
        ts = start_time.replace(':', '').replace('-', '').replace('.', '')[:15]
        table.put_item(Item={
            'module_pk': f'WORKFLOW#{workflow_id}',
            'sk': f'EXEC#{ts}#{execution_id[:8]}',
            'execution_id': execution_id,
            'workflow_id': workflow_id,
            'start_time': start_time,
            'end_time': end_time,
            'step_statuses': step_statuses,
            'status': status,
            'error_messages': errors,
        })
    except Exception as e:
        print(f'Error writing execution record: {e}')


def _emit_summary(workflow_id, execution_id, start_time, end_time,
                  step_statuses, status, errors):
    """Emit execution summary event to EventBridge."""
    try:
        _get_events().put_events(Entries=[{
            'Source': 'agartha.automation',
            'DetailType': 'workflow.execution.complete',
            'Detail': json.dumps({
                'workflow_id': workflow_id,
                'execution_id': execution_id,
                'start_time': start_time,
                'end_time': end_time,
                'step_statuses': step_statuses,
                'status': status,
                'error_messages': errors,
            }),
            'EventBusName': EVENTBRIDGE_BUS,
        }])
    except Exception as e:
        print(f'Error emitting summary event: {e}')
