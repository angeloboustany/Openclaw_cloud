from aws_cdk import (
    Stack,
    CfnOutput,
    aws_apigateway as apigw,
    aws_logs as logs,
)
from constructs import Construct
from stacks.auth_stack import AuthStack


class ApiGwStack(Stack):
    def __init__(self, scope: Construct, construct_id: str, auth_stack: AuthStack, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        log_group = logs.LogGroup(
            self, 'ApiGwAccessLogs',
            log_group_name='/aws/apigateway/agartha-access',
            retention=logs.RetentionDays.ONE_MONTH,
        )

        self.api = apigw.RestApi(
            self, 'AgarthaApi',
            rest_api_name='agartha-api',
            description='Agartha Intelligence Platform API',
            deploy_options=apigw.StageOptions(
                stage_name='v1',
                access_log_destination=apigw.LogGroupLogDestination(log_group),
                access_log_format=apigw.AccessLogFormat.json_with_standard_fields(
                    caller=True, http_method=True, ip=True, protocol=True,
                    request_time=True, resource_path=True, response_length=True,
                    status=True, user=True,
                ),
                throttling_burst_limit=1000,
                throttling_rate_limit=500,
                tracing_enabled=True,
                metrics_enabled=True,
            ),
            default_cors_preflight_options=apigw.CorsOptions(
                allow_origins=apigw.Cors.ALL_ORIGINS,
                allow_methods=apigw.Cors.ALL_METHODS,
            ),
        )

        # Cognito authorizer (attached to API via rest_api parameter)
        self.cognito_authorizer = apigw.CognitoUserPoolsAuthorizer(
            self, 'CognitoAuthorizer',
            cognito_user_pools=[auth_stack.user_pool],
            authorizer_name='agartha-cognito-authorizer',
            identity_source='method.request.header.Authorization',
            results_cache_ttl=None,
        )

        # Health endpoint (no auth, public)
        health = self.api.root.add_resource('health')
        health.add_method('GET', apigw.MockIntegration(
            integration_responses=[apigw.IntegrationResponse(status_code='200')],
            passthrough_behavior=apigw.PassthroughBehavior.NEVER,
            request_templates={'application/json': '{"statusCode": 200}'},
        ), method_responses=[apigw.MethodResponse(status_code='200')])

        # Ping endpoint - uses Cognito auth to bind the authorizer to this API
        ping = self.api.root.add_resource('ping')
        ping.add_method('GET', apigw.MockIntegration(
            integration_responses=[apigw.IntegrationResponse(status_code='200')],
            passthrough_behavior=apigw.PassthroughBehavior.NEVER,
            request_templates={'application/json': '{"statusCode": 200}'},
        ),
            authorization_type=apigw.AuthorizationType.COGNITO,
            authorizer=self.cognito_authorizer,
            method_responses=[apigw.MethodResponse(status_code='200')],
        )

        CfnOutput(self, 'ApiUrl', value=self.api.url, export_name='AgarthaApiUrl')
        CfnOutput(self, 'ApiId', value=self.api.rest_api_id, export_name='AgarthaApiId')
