import json
import os
import boto3
from botocore.exceptions import ClientError


cognito = boto3.client('cognito-idp')
USER_POOL_CLIENT_ID = os.environ.get('USER_POOL_CLIENT_ID', '')


def handler(event, context):
    """POST /v1/auth/mfa/verify - submit TOTP MFA code to complete auth challenge."""
    try:
        body = json.loads(event.get('body') or '{}')
        session = body.get('session')
        mfa_code = body.get('mfa_code')
        username = body.get('username')

        if not session or not mfa_code or not username:
            return {
                'statusCode': 400,
                'body': json.dumps({'error': 'session, username, and mfa_code are required'}),
            }

        response = cognito.respond_to_auth_challenge(
            ClientId=USER_POOL_CLIENT_ID,
            ChallengeName='SOFTWARE_TOKEN_MFA',
            Session=session,
            ChallengeResponses={
                'USERNAME': username,
                'SOFTWARE_TOKEN_MFA_CODE': mfa_code,
            },
        )

        auth_result = response.get('AuthenticationResult', {})
        return {
            'statusCode': 200,
            'body': json.dumps({
                'access_token': auth_result.get('AccessToken'),
                'id_token': auth_result.get('IdToken'),
                'refresh_token': auth_result.get('RefreshToken'),
                'expires_in': auth_result.get('ExpiresIn'),
                'token_type': auth_result.get('TokenType'),
            }),
        }

    except ClientError as e:
        code = e.response['Error']['Code']
        if code in ('CodeMismatchException', 'ExpiredCodeException', 'NotAuthorizedException'):
            return {'statusCode': 401, 'body': json.dumps({'error': 'Invalid or expired MFA code'})}
        return {'statusCode': 500, 'body': json.dumps({'error': str(e)})}
    except Exception as e:
        return {'statusCode': 500, 'body': json.dumps({'error': str(e)})}
