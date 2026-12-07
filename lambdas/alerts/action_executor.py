"""
Alert_Condition Action Executor - triggered by EventBridge alert.fired event.
Executes all actions associated with an Alert_Condition in defined order.
Supports: run_workflow, invoke_tool, send_notification, trigger_playbook, human_review.
"""
import json
import os
import uuid
import boto3
from datetime import datetime, timezone

CONDITIONS_TABLE = os.environ.get('CONDITIONS_TABLE', 'agartha-alert-conditions')
ALERTS_TABLE = os.environ.get('ALERTS_TABLE', 'agartha-alerts')
PLAYBOOKS_TABLE = os.environ.get('PLAYBOOKS_TABLE', 'agartha-playbooks')
MAX_ACTIONS = 10

_dynamodb = None
def _get_dynamodb():
    global _dynamodb
    if _dynamodb is None:
        _dynamodb = boto3.resource('dynamodb')
    return _dynamodb


def handler(event, context):
    """Process alert.fired EventBridge events."""
    detail = event.get('detail', {})
    condition_id = detail.get('condition_id', '')
    alert_id = detail.get('alert_id', '')
    user_id = detail.get('user_id', 'default-user')

    if not condition_id:
        return {'actions_executed': 0}

    condition = _load_condition(condition_id, user_id)
    if not condition:
        print(f'Condition {condition_id} not found')
        return {'actions_executed': 0}

    actions = condition.get('actions', [])[:MAX_ACTIONS]
    if not actions:
        # Check for default playbook auto-trigger
        default_playbook = condition.get('default_playbook')
        if default_playbook:
            actions = [{'type': 'trigger_playbook', 'ref_id': default_playbook}]

    executed = 0
    for i, action in enumerate(actions):
        action_type = action.get('type', '')
        now = datetime.now(timezone.utc).isoformat()
        outcome = 'success'
        error_msg = None

        try:
            _execute_action(action_type, action, detail, user_id)
            executed += 1
        except Exception as e:
            outcome = 'failed'
            error_msg = str(e)
            print(f'Action {i} ({action_type}) failed: {e}')
            _notify_failure(user_id, alert_id, action_type, str(e))
            if not action.get('retry_on_failure', False):
                break  # Halt subsequent actions unless retry configured

        # Write audit record
        _write_audit(condition_id, action_type, detail, outcome, error_msg, now)

    return {'actions_executed': executed}


def _execute_action(action_type: str, action: dict, detail: dict, user_id: str):
    """Execute a single action."""
    ref_id = action.get('ref_id', '')

    if action_type == 'run_workflow':
        _run_workflow(ref_id, detail)

    elif action_type == 'invoke_tool':
        from lambdas.orchestrator.tool_invoker import invoke_tool
        inputs = action.get('input_mapping', {})
        mapped = {k: detail.get(v, v) for k, v in inputs.items()} if inputs else detail
        invoke_tool(ref_id, mapped)

    elif action_type == 'send_notification':
        _send_notification(detail, user_id)

    elif action_type == 'trigger_playbook':
        _trigger_playbook(ref_id, detail, user_id)

    elif action_type == 'human_review':
        _queue_human_review(detail, user_id)

    else:
        raise ValueError(f'Unknown action type: {action_type}')


def _run_workflow(workflow_id: str, detail: dict):
    """Queue a workflow execution."""
    print(f'Queuing workflow {workflow_id} with context: {list(detail.keys())}')


def _send_notification(detail: dict, user_id: str):
    """Send a notification via the notification dispatcher."""
    print(f'Sending notification for alert {detail.get("alert_id")} to user {user_id}')


def _trigger_playbook(playbook_id: str, detail: dict, user_id: str):
    """Trigger a playbook execution."""
    table = _get_dynamodb().Table(PLAYBOOKS_TABLE)
    response = table.query(
        KeyConditionExpression='playbook_pk = :pk',
        ExpressionAttributeValues={':pk': f'PB#{user_id}#{playbook_id}'},
        ScanIndexForward=False,
        Limit=1
    )
    items = response.get('Items', [])
    if not items:
        raise ValueError(f'Playbook {playbook_id} not found')

    from lambdas.playbooks.executor import execute_playbook
    execution_id, result = execute_playbook(
        items[0], detail,
        trigger_source=f"alert:{detail.get('alert_id', '')}"
    )
    print(f'Playbook {playbook_id} triggered: execution {execution_id} status {result.get("status")}')


def _queue_human_review(detail: dict, user_id: str):
    """Create a human review task."""
    task_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc).isoformat()
    table = _get_dynamodb().Table(ALERTS_TABLE)
    table.put_item(Item={
        'alert_pk': f'REVIEW#{user_id}#{task_id}',
        'sk': 'METADATA',
        'task_id': task_id,
        'alert_id': detail.get('alert_id', ''),
        'condition_id': detail.get('condition_id', ''),
        'context': detail,
        'status': 'pending_review',
        'created_at': now,
    })


def _load_condition(condition_id: str, user_id: str) -> dict:
    """Load condition from DynamoDB."""
    table = _get_dynamodb().Table(CONDITIONS_TABLE)
    response = table.get_item(Key={
        'condition_pk': f'COND#{user_id}#{condition_id}',
        'sk': 'METADATA'
    })
    return response.get('Item')


def _write_audit(condition_id, action_type, detail, outcome, error_msg, timestamp):
    """Write action execution audit record."""
    try:
        table = _get_dynamodb().Table(ALERTS_TABLE)
        audit_id = str(uuid.uuid4())
        table.put_item(Item={
            'alert_pk': f'AUDIT#{condition_id}#{audit_id}',
            'sk': 'METADATA',
            'condition_id': condition_id,
            'action_type': action_type,
            'input_provided': json.dumps(detail)[:500],
            'outcome': outcome,
            'error': error_msg,
            'execution_timestamp': timestamp,
        })
    except Exception as e:
        print(f'Error writing audit: {e}')


def _notify_failure(user_id, alert_id, action_type, error):
    """Notify user of action failure."""
    print(f'Action failure: user={user_id} alert={alert_id} action={action_type} error={error}')
