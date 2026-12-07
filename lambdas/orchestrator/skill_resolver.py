"""Skill resolver - resolves Skill definition and executes it."""
import json
import os
import uuid
import boto3
from datetime import datetime, timezone

SKILLS_TABLE = os.environ.get('SKILLS_TABLE', 'agartha-skills')

_dynamodb = None

def _get_dynamodb():
    global _dynamodb
    if _dynamodb is None:
        _dynamodb = boto3.resource('dynamodb')
    return _dynamodb


def resolve_and_execute(skill_id: str, version: str, inputs: dict) -> dict:
    """Resolve a Skill definition and execute it."""
    if not skill_id:
        raise ValueError('skill_id is required')

    skill = _load_skill(skill_id, version)
    if not skill:
        raise ValueError(f'Skill {skill_id} version {version} not found')

    status = skill.get('status', 'active')
    if status == 'degraded':
        print(f'Warning: Skill {skill_id} is degraded - a dependency may be deactivated')
    if status == 'deprecated':
        print(f'Warning: Skill {skill_id} version {version} is deprecated')

    start = datetime.now(timezone.utc)
    result = _execute_skill(skill, inputs)
    end = datetime.now(timezone.utc)
    latency_ms = int((end - start).total_seconds() * 1000)

    # Record execution audit
    _record_audit(skill_id, version, inputs, result, latency_ms)

    return result


def _load_skill(skill_id: str, version: str) -> dict:
    """Load skill definition from DynamoDB."""
    table = _get_dynamodb().Table(SKILLS_TABLE)
    if version:
        response = table.get_item(Key={
            'skill_pk': f'SKILL#{skill_id}',
            'version_sk': f'VERSION#{version}'
        })
        return response.get('Item')
    else:
        # Get latest version
        response = table.query(
            KeyConditionExpression='skill_pk = :pk',
            ExpressionAttributeValues={':pk': f'SKILL#{skill_id}'},
            ScanIndexForward=False,
            Limit=1
        )
        items = response.get('Items', [])
        return items[0] if items else None


def _execute_skill(skill: dict, inputs: dict) -> dict:
    """Execute a skill's implementation (Workflow DAG or Tool invocation sequence)."""
    impl = skill.get('impl', {})
    impl_type = impl.get('type', 'tool_sequence')

    if impl_type == 'tool_sequence':
        return _execute_tool_sequence(impl.get('steps', []), inputs)
    else:
        return {'status': 'executed', 'skill_id': skill.get('skill_id', ''), 'inputs': inputs}


def _execute_tool_sequence(steps: list, inputs: dict) -> dict:
    """Execute a sequence of tool invocations."""
    from lambdas.orchestrator.tool_invoker import invoke_tool
    context = dict(inputs)
    results = []

    for step in steps:
        tool_id = step.get('tool_id', '')
        step_inputs = {k: context.get(v, v) for k, v in step.get('input_mapping', {}).items()}
        result = invoke_tool(tool_id, step_inputs)
        output_mapping = step.get('output_mapping', {})
        for out_key, ctx_key in output_mapping.items():
            context[ctx_key] = result.get(out_key)
        results.append(result)

    return {'steps': results, 'final_context': context}


def _record_audit(skill_id: str, version: str, inputs: dict, result: dict, latency_ms: int):
    """Record skill execution audit in DynamoDB."""
    import hashlib
    try:
        input_hash = hashlib.sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest()[:16]
        output_hash = hashlib.sha256(json.dumps(result, sort_keys=True).encode()).hexdigest()[:16]
        table = _get_dynamodb().Table(SKILLS_TABLE)
        table.put_item(Item={
            'skill_pk': f'AUDIT#{skill_id}',
            'version_sk': f'EXEC#{datetime.now(timezone.utc).isoformat()}',
            'skill_id': skill_id,
            'skill_version': version,
            'input_hash': input_hash,
            'output_hash': output_hash,
            'latency_ms': latency_ms,
            'execution_result': 'success',
            'executed_at': datetime.now(timezone.utc).isoformat(),
        })
    except Exception as e:
        print(f'Error recording skill audit: {e}')
