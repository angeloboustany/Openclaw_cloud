import json
import os
import boto3
from botocore.exceptions import ClientError


cognito = boto3.client('cognito-idp')
USER_POOL_CLIENT_ID = os.environ.get('USER_POOL_CLIENT_ID', '')


def handler(event, context):
    """POST /v1/auth/token - initiate Cognito auth flow and return JWT tokens."""
    try:
        body = json.loads(event.get('body') or '{}')
        username = body.get('username')
        password = body.get('password')

        if not username or not password:
            return {
                'statusCode': 400,
                'body': json.dumps({'error': 'username and password are required'}),
            }

        response = cognito.initiate_auth(
            AuthFlow='USER_PASSWORD_AUTH',
            AuthParameters={'USERNAME': username, 'PASSWORD': password},
            ClientId=USER_POOL_CLIENT_ID,
        )

        auth_result = response.get('AuthenticationResult')
        challenge = response.get('ChallengeName')

        if challenge:
            return {
                'statusCode': 200,
                'body': json.dumps({
                    'challenge': challenge,
                    'session': response.get('Session'),
                }),
            }

        return {
            'statusCode': 200,
            'body': json.dumps({
                'access_token': auth_result['AccessToken'],
                'id_token': auth_result['IdToken'],
                'refresh_token': auth_result['RefreshToken'],
                'expires_in': auth_result['ExpiresIn'],
                'token_type': auth_result['TokenType'],
            }),
        }

    except ClientError as e:
        code = e.response['Error']['Code']
        if code in ('NotAuthorizedException', 'UserNotFoundException'):
            return {'statusCode': 401, 'body': json.dumps({'error': 'Invalid credentials'})}
        return {'statusCode': 500, 'body': json.dumps({'error': str(e)})}
    except Exception as e:
        return {'statusCode': 500, 'body': json.dumps({'error': str(e)})}
