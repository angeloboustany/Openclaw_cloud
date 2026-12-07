import json
import os
import boto3
from botocore.exceptions import ClientError


cognito = boto3.client('cognito-idp')
USER_POOL_CLIENT_ID = os.environ.get('USER_POOL_CLIENT_ID', '')


def handler(event, context):
    """POST /v1/auth/refresh - refresh session using a refresh token."""
    try:
        body = json.loads(event.get('body') or '{}')
        refresh_token = body.get('refresh_token')

        if not refresh_token:
            return {
                'statusCode': 400,
                'body': json.dumps({'error': 'refresh_token is required'}),
            }

        response = cognito.initiate_auth(
            AuthFlow='REFRESH_TOKEN_AUTH',
            AuthParameters={'REFRESH_TOKEN': refresh_token},
            ClientId=USER_POOL_CLIENT_ID,
        )

        auth_result = response.get('AuthenticationResult', {})
        return {
            'statusCode': 200,
            'body': json.dumps({
                'access_token': auth_result.get('AccessToken'),
                'id_token': auth_result.get('IdToken'),
                'expires_in': auth_result.get('ExpiresIn'),
                'token_type': auth_result.get('TokenType'),
            }),
        }

    except ClientError as e:
        code = e.response['Error']['Code']
        if code in ('NotAuthorizedException', 'InvalidParameterException'):
            return {'statusCode': 401, 'body': json.dumps({'error': 'Invalid or expired refresh token'})}
        return {'statusCode': 500, 'body': json.dumps({'error': str(e)})}
    except Exception as e:
        return {'statusCode': 500, 'body': json.dumps({'error': str(e)})}
