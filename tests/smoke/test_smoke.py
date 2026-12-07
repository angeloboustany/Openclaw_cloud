"""
Smoke tests - validate project structure, syntax, and configuration.
These run without AWS credentials and verify the codebase is deployment-ready.
"""
import os
import json
import pytest


# Project structure

def test_cdk_json_exists():
    assert os.path.exists('cdk.json'), 'cdk.json must exist'
    with open('cdk.json') as f:
        config = json.load(f)
    assert 'app' in config


def test_requirements_txt_exists():
    assert os.path.exists('requirements.txt')


def test_openclaw_soul_md_exists():
    assert os.path.exists('openclaw/SOUL.md')
    with open('openclaw/SOUL.md') as f:
        content = f.read()
    assert 'Agartha' in content
    assert 'NEVER expose raw credentials' in content


def test_openclaw_skills_exist():
    skills_dir = 'openclaw/skills'
    assert os.path.isdir(skills_dir)
    skill_files = [f for f in os.listdir(skills_dir) if f.endswith('.md')]
    assert len(skill_files) >= 9, f'Expected at least 9 skills, found {len(skill_files)}'


def test_all_lambda_packages_have_init():
    """Every lambdas subdirectory should have an __init__.py."""
    lambda_dirs = [
        'lambdas/shared', 'lambdas/auth', 'lambdas/subscriptions',
        'lambdas/feeds', 'lambdas/pipeline', 'lambdas/ontology',
        'lambdas/alerts', 'lambdas/watches', 'lambdas/playbooks',
        'lambdas/tools', 'lambdas/skills', 'lambdas/modules',
        'lambdas/research', 'lambdas/dev', 'lambdas/automation',
        'lambdas/intel', 'lambdas/orchestrator', 'lambdas/health',
    ]
    missing = [d for d in lambda_dirs if not os.path.exists(f'{d}/__init__.py')]
    assert not missing, f'Missing __init__.py in: {missing}'


def test_all_stacks_exist():
    """All CDK stacks should exist."""
    stacks = [
        'stacks/network_stack.py', 'stacks/kms_stack.py', 'stacks/iam_stack.py',
        'stacks/sqs_stack.py', 'stacks/eventbridge_stack.py', 'stacks/auth_stack.py',
        'stacks/apigw_stack.py', 'stacks/dynamodb_stack.py', 'stacks/s3_stack.py',
        'stacks/neptune_stack.py', 'stacks/opensearch_stack.py',
        'stacks/openclaw_stack.py', 'stacks/observability_stack.py',
        'stacks/security_stack.py',
    ]
    missing = [s for s in stacks if not os.path.exists(s)]
    assert not missing, f'Missing stacks: {missing}'


# Keyword parser correctness

def test_keyword_parser_all_operators():
    from lambdas.shared.keyword_parser import evaluate
    text = 'US Treasury imposes sanctions on Iranian oil exporters'
    assert evaluate('sanctions AND iran', text) is True
    assert evaluate('sanctions OR china', text) is True
    assert evaluate('NOT china', text) is True
    assert evaluate('(iran OR russia) AND sanctions', text) is True
    assert evaluate('china AND russia', text) is False


# Schema validator

def test_schema_validator_accepts_valid_json_schema():
    from lambdas.shared.schema_validator import validate_schema
    valid, err = validate_schema({'type': 'object', 'properties': {'name': {'type': 'string'}}})
    assert valid is True
    assert err == ''


def test_schema_validator_rejects_invalid_type():
    from lambdas.shared.schema_validator import validate_schema
    valid, err = validate_schema({'type': 'invalid_type_xyz'})
    assert valid is False


def test_schema_validator_accepts_openapi():
    from lambdas.shared.schema_validator import validate_schema
    valid, err = validate_schema({
        'openapi': '3.0.0',
        'info': {'title': 'Test', 'version': '1.0'},
        'paths': {}
    })
    assert valid is True


# Item schema

def test_normalized_item_hash_computed():
    from lambdas.shared.item_schema import NormalizedItem
    item = NormalizedItem(
        feed_id='f1', source_url='https://example.com',
        title='Test', body='Body text', published_at='2026-01-01T00:00:00Z'
    )
    assert len(item.content_hash) == 64
    assert item.item_id != ''


def test_normalized_item_dedup_same_content():
    from lambdas.shared.item_schema import NormalizedItem
    item1 = NormalizedItem(feed_id='f1', source_url='https://x.com', title='T', body='B', published_at='2026-01-01T00:00:00Z')
    item2 = NormalizedItem(feed_id='f1', source_url='https://x.com', title='T', body='B', published_at='2026-01-01T00:00:00Z')
    assert item1.content_hash == item2.content_hash
