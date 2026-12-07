"""Playbook execution integration tests."""
import json
import pytest
from unittest.mock import patch, MagicMock


def test_playbook_executor_ordered_actions():
    """Actions execute in defined order and output chains to next action."""
    from lambdas.playbooks.executor import execute_playbook

    call_order = []

    def mock_execute_action(action_type, action, context):
        call_order.append(action_type)
        return {'result': f'{action_type}_done', 'order': len(call_order)}

    playbook = {
        'playbook_id': 'pb-1',
        'user_id': 'default-user',
        'version': '1.0.0',
        'actions': [
            {'order': 1, 'type': 'notification', 'ref_id': None},
            {'order': 2, 'type': 'human_review', 'ref_id': 'review-1'},
        ]
    }

    with patch('lambdas.playbooks.executor._execute_action', side_effect=mock_execute_action), \
         patch('lambdas.playbooks.executor._write_execution_record'), \
         patch('lambdas.playbooks.executor._get_dynamodb'):
        execution_id, result = execute_playbook(playbook, {'alert_id': 'alert-1'})

    assert result['status'] == 'completed'
    assert call_order == ['notification', 'human_review']


def test_playbook_executor_halts_on_failure():
    """Playbook halts subsequent actions when one fails."""
    from lambdas.playbooks.executor import execute_playbook

    call_count = [0]

    def mock_execute_action(action_type, action, context):
        call_count[0] += 1
        if action_type == 'tool':
            raise RuntimeError('Tool failed')
        return {}

    playbook = {
        'playbook_id': 'pb-2',
        'user_id': 'default-user',
        'version': '1.0.0',
        'actions': [
            {'order': 1, 'type': 'tool', 'ref_id': 'tool-1'},
            {'order': 2, 'type': 'notification', 'ref_id': None},  # Should not execute
        ]
    }

    with patch('lambdas.playbooks.executor._execute_action', side_effect=mock_execute_action), \
         patch('lambdas.playbooks.executor._write_execution_record'), \
         patch('lambdas.playbooks.executor._notify_failure'), \
         patch('lambdas.playbooks.executor._get_dynamodb'):
        execution_id, result = execute_playbook(playbook, {})

    assert result['status'] == 'failed'
    assert call_count[0] == 1  # Only first action attempted


def test_playbook_skip_condition():
    """Action with skip_condition=True is skipped."""
    from lambdas.playbooks.executor import _evaluate_skip_condition
    assert _evaluate_skip_condition('status == "skipped"', {'status': 'skipped'}) is True
    assert _evaluate_skip_condition('status == "skipped"', {'status': 'active'}) is False
    assert _evaluate_skip_condition('not result', {'result': None}) is True
    assert _evaluate_skip_condition('not result', {'result': 'data'}) is False


def test_playbook_version_immutability():
    """Creating a playbook with existing version returns 409."""
    from lambdas.playbooks.create import handler
    import json

    with patch('lambdas.playbooks.create._get_dynamodb') as mock_ddb:
        mock_table = MagicMock()
        mock_table.put_item.side_effect = Exception('ConditionalCheckFailedException')
        mock_ddb.return_value = MagicMock(Table=lambda _: mock_table)

        event = {'body': json.dumps({
            'name': 'Test Playbook',
            'version': '1.0.0',
            'actions': [{'type': 'notification', 'ref_id': None}]
        }), 'requestContext': {}}
        result = handler(event, {})
        assert result['statusCode'] == 409
