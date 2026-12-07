from aws_cdk import (
    Stack,
    CfnOutput,
    Duration,
    aws_cognito as cognito,
)
from constructs import Construct


class AuthStack(Stack):
    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        access_token_validity_hours = self.node.try_get_context("accessTokenValidityHours") or 1
        refresh_token_validity_hours = self.node.try_get_context("refreshTokenValidityHours") or 24

        self.user_pool = cognito.UserPool(
            self, "AgarthaUserPool",
            user_pool_name="agartha-users",
            self_sign_up_enabled=False,
            sign_in_aliases=cognito.SignInAliases(username=True, email=True),
            mfa=cognito.Mfa.REQUIRED,
            mfa_second_factor=cognito.MfaSecondFactor(otp=True, sms=False),
            password_policy=cognito.PasswordPolicy(
                min_length=12,
                require_uppercase=True,
                require_lowercase=True,
                require_digits=True,
                require_symbols=True,
            ),
            account_recovery=cognito.AccountRecovery.NONE,
        )

        self.user_pool_client = self.user_pool.add_client(
            "AgarthaAppClient",
            user_pool_client_name="agartha-app-client",
            auth_flows=cognito.AuthFlow(
                user_password=True,
                user_srp=True,
            ),
            access_token_validity=Duration.hours(int(access_token_validity_hours)),
            refresh_token_validity=Duration.hours(int(refresh_token_validity_hours)),
            id_token_validity=Duration.hours(int(access_token_validity_hours)),
            prevent_user_existence_errors=True,
        )

        CfnOutput(self, "UserPoolId", value=self.user_pool.user_pool_id, export_name="AgarthaUserPoolId")
        CfnOutput(self, "UserPoolClientId", value=self.user_pool_client.user_pool_client_id, export_name="AgarthaUserPoolClientId")
