"""POST /v1/workflows/{id}/run - trigger a workflow execution."""
import json
import os
import boto3

WORKFLOWS_TABLE = os.environ.get('WORKFLOWS_TABLE', 'agartha-module-registry')

_dynamodb = None
def _get_dynamodb():
    global _dynamodb
    if _dynamodb is None:
        _dynamodb = boto3.resource('dynamodb')
    return _dynamodb


def handler(event, context):
    try:
        workflow_id = (event.get('pathParameters') or {}).get('id')
        if not workflow_id:
            return _error(400, 'workflow id is required')

        table = _get_dynamodb().Table(WORKFLOWS_TABLE)
        response = table.get_item(Key={'module_pk': f'WORKFLOW#{workflow_id}', 'sk': 'METADATA'})
        workflow = response.get('Item')
        if not workflow:
            return _error(404, 'Workflow not found')

        body = json.loads(event.get('body') or '{}')
        inputs = body.get('inputs', {})

        from lambdas.automation.executor import execute_workflow
        execution_id, result = execute_workflow(workflow, inputs)

        return {'statusCode': 200, 'body': json.dumps({
            'execution_id': execution_id,
            'workflow_id': workflow_id,
            'status': result.get('status', 'completed'),
        })}
    except Exception as e:
        return _error(500, str(e))


def _error(code, msg):
    return {'statusCode': code, 'body': json.dumps({'error': msg})}
