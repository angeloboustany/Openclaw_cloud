"""
End-to-end ingestion pipeline smoke test.
Tests the pipeline logic in isolation using mocks without real AWS services.
"""
import json
import uuid
import pytest
from unittest.mock import patch, MagicMock, call
from datetime import datetime, timezone


# helpers

def _make_item(feed_id='feed-1', title='US sanctions Iran', body='Washington targets Tehran oil exports'):
    content_hash = str(uuid.uuid4()).replace('-', '')
    return {
        'feed_id': feed_id,
        'item_id': str(uuid.uuid4()),
        'source_url': 'https://reuters.com/article/test',
        'title': title,
        'body': body,
        'published_at': datetime.now(timezone.utc).isoformat(),
        'content_hash': content_hash,
    }


def _sqs_event(item: dict) -> dict:
    return {'Records': [{'body': json.dumps(item)}]}


# Stage 1: item_schema normalization

def test_rss_entry_normalization():
    from lambdas.shared.item_schema import NormalizedItem
    entry = {
        'title': 'US sanctions Iran',
        'summary': 'Washington targets Tehran oil exports',
        'link': 'https://reuters.com/article/test',
        'published': '2026-04-05T06:14:00Z',
    }
    item = NormalizedItem.from_rss_entry(entry, 'feed-1')
    assert item.title == 'US sanctions Iran'
    assert item.source_url == 'https://reuters.com/article/test'
    assert item.feed_id == 'feed-1'
    assert len(item.content_hash) == 64  # SHA-256 hex


def test_rest_response_normalization():
    from lambdas.shared.item_schema import NormalizedItem
    data = {'headline': 'US sanctions Iran', 'content': 'Full text', 'url': 'https://ap.org/test'}
    mapping = {'title': 'headline', 'body': 'content', 'source_url': 'url'}
    item = NormalizedItem.from_rest_response(data, 'feed-2', mapping)
    assert item.title == 'US sanctions Iran'
    assert item.source_url == 'https://ap.org/test'


# Stage 2: keyword parser

def test_keyword_parser_and():
    from lambdas.shared.keyword_parser import evaluate
    assert evaluate('iran AND sanctions', 'US sanctions Iran oil') is True
    assert evaluate('iran AND china', 'US sanctions Iran oil') is False


def test_keyword_parser_or():
    from lambdas.shared.keyword_parser import evaluate
    assert evaluate('iran OR russia', 'US sanctions Iran oil') is True
    assert evaluate('china OR russia', 'US sanctions Iran oil') is False


def test_keyword_parser_not():
    from lambdas.shared.keyword_parser import evaluate
    assert evaluate('sanctions AND NOT china', 'US sanctions Iran oil') is True


# Stage 3: filter/score/dedup

@patch('lambdas.pipeline.filter_score_dedup._get_dynamodb')
@patch('lambdas.pipeline.filter_score_dedup._get_sqs')
@patch('lambdas.pipeline.filter_score_dedup.get_item')
@patch('lambdas.pipeline.filter_score_dedup.put_item')
def test_filter_passes_matching_item(mock_put, mock_get, mock_get_sqs, mock_get_ddb):
    from lambdas.pipeline.filter_score_dedup import handler
    mock_get.return_value = None
    mock_sqs = MagicMock()
    mock_get_sqs.return_value = mock_sqs
    mock_table = MagicMock()
    mock_table.scan.return_value = {'Items': [{
        'subscription_id': 'sub-1', 'keyword_expr': 'iran AND sanctions',
        'min_score': '0.4', 'enabled': True, 'sk': 'METADATA',
    }]}
    mock_ddb = MagicMock()
    mock_ddb.Table.return_value = mock_table
    mock_get_ddb.return_value = mock_ddb
    item = _make_item(title='US sanctions Iran', body='Washington targets Tehran oil exports')
    result = handler(_sqs_event(item), {})
    assert result['passed'] == 1
    assert result['discarded'] == 0
    mock_sqs.send_message.assert_called_once()


@patch('lambdas.pipeline.filter_score_dedup._get_dynamodb')
@patch('lambdas.pipeline.filter_score_dedup._get_sqs')
@patch('lambdas.pipeline.filter_score_dedup.get_item')
@patch('lambdas.pipeline.filter_score_dedup.put_item')
def test_filter_discards_irrelevant_item(mock_put, mock_get, mock_get_sqs, mock_get_ddb):
    from lambdas.pipeline.filter_score_dedup import handler
    mock_get.return_value = None
    mock_sqs = MagicMock()
    mock_get_sqs.return_value = mock_sqs
    mock_table = MagicMock()
    mock_table.scan.return_value = {'Items': [{
        'subscription_id': 'sub-1', 'keyword_expr': 'iran AND sanctions',
        'min_score': '0.4', 'enabled': True, 'sk': 'METADATA',
    }]}
    mock_ddb = MagicMock()
    mock_ddb.Table.return_value = mock_table
    mock_get_ddb.return_value = mock_ddb
    item = _make_item(title='France climate policy', body='Paris announces new carbon targets')
    result = handler(_sqs_event(item), {})
    assert result['discarded'] == 1
    mock_sqs.send_message.assert_not_called()


# Stage 4: S3 writer

@patch('lambdas.pipeline.s3_writer._get_sqs')
@patch('lambdas.pipeline.s3_writer._get_s3')
def test_s3_writer_stores_and_forwards(mock_get_s3, mock_get_sqs):
    from lambdas.pipeline.s3_writer import handler

    mock_s3 = MagicMock()
    mock_sqs = MagicMock()
    mock_get_s3.return_value = mock_s3
    mock_get_sqs.return_value = mock_sqs

    item = {**_make_item(), 'relevance_score': 0.85, 'matched_subs': ['sub-1']}
    result = handler(_sqs_event(item), {})

    assert result['written'] == 1
    mock_s3.put_object.assert_called_once()
    mock_sqs.send_message.assert_called_once()
    forwarded = json.loads(mock_sqs.send_message.call_args[1]['MessageBody'])
    assert 's3_key' in forwarded


# Stage 5: extractor

@patch('lambdas.pipeline.extractor._get_sqs')
@patch('lambdas.pipeline.extractor.llm_client')
def test_extractor_produces_graph_fragment(mock_llm, mock_get_sqs):
    from lambdas.pipeline.extractor import handler

    mock_sqs = MagicMock()
    mock_get_sqs.return_value = mock_sqs
    mock_llm.complete_json.return_value = {
        'nodes': [
            {'id': 'us_treasury', 'type': 'organization', 'name': 'US Treasury', 'aliases': ['Treasury']},
            {'id': 'iran', 'type': 'location', 'name': 'Iran', 'aliases': []},
        ],
        'edges': [
            {'source_id': 'us_treasury', 'target_id': 'iran', 'type': 'SANCTIONED', 'confidence': 0.9}
        ]
    }

    item = {**_make_item(), 's3_key': 'feed-1/2026/04/05/test.json', 'relevance_score': 0.85}
    result = handler(_sqs_event(item), {})

    assert result['extracted'] == 2
    mock_sqs.send_message.assert_called_once()
    payload = json.loads(mock_sqs.send_message.call_args[1]['MessageBody'])
    assert len(payload['fragment']['nodes']) == 2
    assert len(payload['fragment']['edges']) == 1


# Stage 6: graph writer

@patch('lambdas.pipeline.graph_writer._get_events')
@patch('lambdas.pipeline.graph_writer._get_dynamodb')
@patch('lambdas.pipeline.graph_writer.put_item')
def test_graph_writer_stores_item_and_fires_event(mock_put, mock_get_ddb, mock_get_events):
    from lambdas.pipeline.graph_writer import handler

    mock_events = MagicMock()
    mock_get_events.return_value = mock_events
    mock_get_ddb.return_value = MagicMock()

    item = {**_make_item(), 's3_key': 'feed-1/2026/04/05/test.json',
            'relevance_score': 0.85, 'matched_subs': ['sub-1']}
    payload = {'item': item, 'resolved_node_ids': ['node-1', 'node-2']}
    event = {'Records': [{'body': json.dumps(payload)}]}

    result = handler(event, {})

    assert result['written'] == 1
    mock_put.assert_called_once()
    mock_events.put_events.assert_called_once()
    event_detail = json.loads(mock_events.put_events.call_args[1]['Entries'][0]['Detail'])
    assert 'touched_node_ids' in event_detail


# Stage 7: alert evaluator

@patch('lambdas.pipeline.alert_evaluator._get_events')
@patch('lambdas.pipeline.alert_evaluator._get_dynamodb')
def test_alert_evaluator_fires_on_match(mock_get_ddb, mock_get_events):
    from lambdas.pipeline.alert_evaluator import handler

    mock_events = MagicMock()
    mock_get_events.return_value = mock_events
    mock_table = MagicMock()
    mock_table.scan.return_value = {'Items': [{
        'condition_id': 'cond-1',
        'user_id': 'default-user',
        'name': 'Iran Watch',
        'target_field': '',
        'operator': 'equals',
        'threshold': '',
        'enabled': True,
        'muted_until': None,
        'actions': [],
        'default_playbook': None,
        'sk': 'METADATA',
    }]}
    mock_ddb = MagicMock()
    mock_ddb.Table.return_value = mock_table
    mock_get_ddb.return_value = mock_ddb

    event = {
        'detail-type': 'subscription.matched',
        'detail': {
            'subscription_id': 'sub-1',
            'item_id': 'item-1',
            'source_url': 'https://reuters.com/test',
            'relevance_score': 0.85,
            'matched_at': datetime.now(timezone.utc).isoformat(),
        }
    }
    result = handler(event, {})
    assert result['alerts_fired'] >= 1
