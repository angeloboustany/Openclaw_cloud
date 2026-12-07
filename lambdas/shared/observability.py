"""
Structured JSON logging decorator and X-Ray tracing helpers for all Lambda handlers.
Emits: request_id, service_name, action, latency_ms, http_status.
"""
import json
import time
import os
import functools
from datetime import datetime, timezone


def log_handler(service_name: str, action: str):
    """Decorator that wraps a Lambda handler with structured logging."""
    def decorator(func):
        @functools.wraps(func)
        def wrapper(event, context):
            start = time.time()
            request_id = (context.aws_request_id
                          if hasattr(context, 'aws_request_id')
                          else 'local')
            user_id = _extract_user_id(event)
            status_code = 500
            try:
                result = func(event, context)
                status_code = result.get('statusCode', 200) if isinstance(result, dict) else 200
                return result
            except Exception as e:
                _log(request_id, user_id, service_name, action,
                     int((time.time() - start) * 1000), 500)
                raise
            finally:
                _log(request_id, user_id, service_name, action,
                     int((time.time() - start) * 1000), status_code)
        return wrapper
    return decorator


def _log(request_id, user_id, service, action, latency_ms, status_code):
    print(json.dumps({
        'timestamp': datetime.now(timezone.utc).isoformat(),
        'request_id': request_id,
        'user_id': user_id,
        'service': service,
        'action': action,
        'latency_ms': latency_ms,
        'status_code': status_code,
    }))


def _extract_user_id(event: dict) -> str:
    claims = (event.get('requestContext') or {}).get('authorizer', {}).get('claims', {})
    return claims.get('sub', 'unknown')
