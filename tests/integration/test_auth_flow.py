"""Auth flow integration tests: JWT validation and 401 on unauthenticated requests."""
import json
import pytest
from unittest.mock import patch, MagicMock


def test_unauthenticated_request_returns_401():
    """API Gateway should return 401 for requests without Authorization header."""
    from lambdas.auth.middleware import require_auth
    with pytest.raises(ValueError, match='Missing or invalid Authorization header'):
        require_auth({'headers': {}})


def test_invalid_token_format_raises():
    from lambdas.auth.middleware import validate_token
    with pytest.raises(ValueError, match='Invalid token format'):
        validate_token('not.a.valid.jwt.token', 'pool', 'client')


def test_expired_token_raises():
    import base64, json, time
    from lambdas.auth.middleware import validate_token
    payload = {'sub': 'user-1', 'exp': int(time.time()) - 3600}
    encoded = base64.urlsafe_b64encode(json.dumps(payload).encode()).decode().rstrip('=')
    token = f'header.{encoded}.signature'
    with pytest.raises(ValueError, match='Token expired'):
        validate_token(token, 'pool', 'client')


def test_valid_token_returns_claims():
    import base64, json, time
    from lambdas.auth.middleware import validate_token
    payload = {'sub': 'user-1', 'exp': int(time.time()) + 3600}
    encoded = base64.urlsafe_b64encode(json.dumps(payload).encode()).decode().rstrip('=')
    token = f'header.{encoded}.signature'
    claims = validate_token(token, 'pool', 'client')
    assert claims['sub'] == 'user-1'


def test_bearer_prefix_required():
    from lambdas.auth.middleware import require_auth
    with pytest.raises(ValueError):
        require_auth({'headers': {'Authorization': 'Basic abc123'}})
