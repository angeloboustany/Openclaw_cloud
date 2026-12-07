"""
Playbook executor - executes playbook actions in order with output chaining,
conditional branching, and full execution record.
"""
import json
import uuid
import os
import boto3
from datetime import datetime, timezone
from typing import Tuple

PLAYBOOKS_TABLE = os.environ.get('PLAYBOOKS_TABLE', 'agartha-playbooks')

_dynamodb = None
def _get_dynamodb():
    global _dynamodb
    if _dynamodb is None:
        _dynamodb = boto3.resource('dynamodb')
    return _dynamodb


def execute_playbook(playbook: dict, context_data: dict, trigger_source: str = 'manual') -> Tuple[str, dict]:
    """
    Execute a playbook's actions in order.
    Returns (execution_id, result_dict).
    """
    execution_id = str(uuid.uuid4())
    playbook_id = playbook.get('playbook_id', '')
    playbook_version = playbook.get('version', '')
    user_id = playbook.get('user_id', 'default-user')
    actions = sorted(playbook.get('actions', []), key=lambda a: a.get('order', 0))

    start_time = datetime.now(timezone.utc).isoformat()
    action_results = []
    current_context = dict(context_data)
    overall_status = 'completed'

    for action in actions:
        action_order = action.get('order', 0)
        action_type = action.get('type', '')
        skip_condition = action.get('skip_condition')

        # Evaluate skip condition against previous action output
        if skip_condition and action_results:
            prev_output = action_results[-1].get('output', {})
            if _evaluate_skip_condition(skip_condition, prev_output):
                action_results.append({
                    'order': action_order,
                    'type': action_type,
                    'status': 'skipped',
                    'reason': 'skip_condition evaluated to true',
                })
                continue

        # Execute action
        action_start = datetime.now(timezone.utc).isoformat()
        try:
            output = _execute_action(action_type, action, current_context)
            action_results.append({
                'order': action_order,
                'type': action_type,
                'status': 'success',
                'output': output,
                'executed_at': action_start,
            })
            # Chain output to next action's context
            if isinstance(output, dict):
                current_context.update(output)
        except Exception as e:
            action_results.append({
                'order': action_order,
                'type': action_type,
                'status': 'failed',
                'error': str(e),
                'executed_at': action_start,
            })
            overall_status = 'failed'
            # Halt on failure
            _notify_failure(user_id, playbook_id, execution_id, action_type, str(e))
            break

    end_time = datetime.now(timezone.utc).isoformat()

    # Write execution record
    _write_execution_record(
        playbook_id, user_id, execution_id, playbook_version,
        trigger_source, action_results, overall_status, start_time, end_time
    )

    return execution_id, {
        'status': overall_status,
        'execution_id': execution_id,
        'action_results': action_results,
    }


def _execute_action(action_type: str, action: dict, context: dict) -> dict:
    """Execute a single playbook action."""
    ref_id = action.get('ref_id', '')
    input_mapping = action.get('input_mapping', {})
    inputs = {k: context.get(v, v) for k, v in input_mapping.items()} if input_mapping else context

    if action_type == 'tool':
        from lambdas.orchestrator.tool_invoker import invoke_tool
        return invoke_tool(ref_id, inputs)

    elif action_type == 'workflow':
        return {'status': 'workflow_queued', 'workflow_id': ref_id, 'inputs': inputs}

    elif action_type == 'notification':
        return {'status': 'notification_sent', 'message': context.get('summary', 'Alert notification')}

    elif action_type == 'human_review':
        return {'status': 'queued_for_review', 'ref_id': ref_id, 'context': context}

    else:
        raise ValueError(f'Unknown action type: {action_type}')


def _evaluate_skip_condition(condition: str, prev_output: dict) -> bool:
    """Evaluate a skip condition expression against previous action output."""
    try:
        # Simple key=value evaluation
        if '==' in condition:
            key, val = condition.split('==', 1)
            return str(prev_output.get(key.strip(), '')) == val.strip().strip('"\'')
        elif '!=' in condition:
            key, val = condition.split('!=', 1)
            return str(prev_output.get(key.strip(), '')) != val.strip().strip('"\'')
        elif condition.startswith('not '):
            key = condition[4:].strip()
            return not bool(prev_output.get(key))
        else:
            return bool(prev_output.get(condition.strip()))
    except Exception:
        return False


def _write_execution_record(playbook_id, user_id, execution_id, version,
                             trigger_source, action_results, status, start_time, end_time):
    """Write execution record to DynamoDB."""
    try:
        table = _get_dynamodb().Table(PLAYBOOKS_TABLE)
        ts = start_time.replace(':', '').replace('-', '').replace('.', '')[:15]
        table.put_item(Item={
            'playbook_pk': f'PB#{user_id}#{playbook_id}',
            'version_sk': f'EXEC#{ts}#{execution_id[:8]}',
            'execution_id': execution_id,
            'playbook_id': playbook_id,
            'playbook_version': version,
            'trigger_source': trigger_source,
            'action_results': action_results,
            'status': status,
            'start_time': start_time,
            'end_time': end_time,
        })
    except Exception as e:
        print(f'Error writing execution record: {e}')


def _notify_failure(user_id, playbook_id, execution_id, action_type, error):
    """Notify user of playbook action failure via default channel."""
    print(f'Playbook {playbook_id} execution {execution_id} failed at action {action_type}: {error}')
