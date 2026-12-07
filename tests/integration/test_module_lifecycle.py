"""Module lifecycle integration tests: register, enable, and disable."""
import json
import pytest
from unittest.mock import patch, MagicMock


@patch('lambdas.modules.register._get_dynamodb')
def test_module_registration(mock_get_ddb):
    from lambdas.modules.register import handler
    mock_table = MagicMock()
    mock_get_ddb.return_value = MagicMock(Table=lambda _: mock_table)

    event = {'body': json.dumps({
        'name': 'test-module',
        'version': '1.0.0',
        'description': 'Test module',
        'tools': [],
        'skills': [],
    })}
    result = handler(event, {})
    assert result['statusCode'] == 200
    data = json.loads(result['body'])
    assert data['registered'] is True
    assert data['name'] == 'test-module'


@patch('lambdas.modules.disable._get_dynamodb')
def test_always_on_module_cannot_be_disabled(mock_get_ddb):
    from lambdas.modules.disable import handler
    event = {'pathParameters': {'name': 'intel-alert-engine'}}
    result = handler(event, {})
    assert result['statusCode'] == 403
    assert 'always-on' in json.loads(result['body'])['error']


@patch('lambdas.modules.enable._get_dynamodb')
def test_enable_module_not_found(mock_get_ddb):
    from lambdas.modules.enable import handler
    mock_table = MagicMock()
    mock_table.get_item.return_value = {}  # No Item
    mock_get_ddb.return_value = MagicMock(Table=lambda _: mock_table)

    event = {'pathParameters': {'name': 'nonexistent-module'}}
    result = handler(event, {})
    assert result['statusCode'] == 404
