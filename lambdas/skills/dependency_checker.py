"""
Dependency checker - marks skills as degraded when a Tool or Skill they
depend on is deactivated. Called when a Tool/Skill is deleted or disabled.
"""
import json
import os
import boto3
from datetime import datetime, timezone

SKILLS_TABLE = os.environ.get('SKILLS_TABLE', 'agartha-skills')

_dynamodb = None
def _get_dynamodb():
    global _dynamodb
    if _dynamodb is None:
        _dynamodb = boto3.resource('dynamodb')
    return _dynamodb


def check_and_mark_degraded(deactivated_id: str, deactivated_type: str = 'tool') -> int:
    """
    Scan all skills and mark as degraded if they reference the deactivated tool/skill.
    Returns count of skills marked degraded.
    """
    table = _get_dynamodb().Table(SKILLS_TABLE)
    response = table.scan(
        FilterExpression="begins_with(version_sk, :v) AND #status = :active",
        ExpressionAttributeValues={':v': 'VERSION#', ':active': 'active'},
        ExpressionAttributeNames={'#status': 'status'}
    )
    skills = response.get('Items', [])
    degraded_count = 0

    for skill in skills:
        impl = skill.get('impl', {})
        if _references_deactivated(impl, deactivated_id, deactivated_type):
            table.update_item(
                Key={'skill_pk': skill['skill_pk'], 'version_sk': skill['version_sk']},
                UpdateExpression='SET #status = :degraded, degraded_reason = :reason',
                ExpressionAttributeNames={'#status': 'status'},
                ExpressionAttributeValues={
                    ':degraded': 'degraded',
                    ':reason': f'{deactivated_type} {deactivated_id} was deactivated',
                }
            )
            degraded_count += 1

    return degraded_count


def _references_deactivated(impl: dict, deactivated_id: str, deactivated_type: str) -> bool:
    """Check if a skill implementation references the deactivated dependency."""
    if not impl:
        return False

    impl_str = json.dumps(impl)

    if deactivated_type == 'tool':
        return deactivated_id in impl_str and 'tool_id' in impl_str
    elif deactivated_type == 'skill':
        return deactivated_id in impl_str and 'skill_id' in impl_str

    return False


def handler(event, context):
    """Lambda handler for dependency check events."""
    detail = event.get('detail', {})
    deactivated_id = detail.get('id', '')
    deactivated_type = detail.get('type', 'tool')

    if not deactivated_id:
        return {'degraded': 0}

    count = check_and_mark_degraded(deactivated_id, deactivated_type)
    return {'degraded': count}
