"""POST /v1/dev/generate - AI-powered code generation."""
import json
import os
from lambdas.shared import llm_client
from lambdas.dev.session_context import get_session_context, add_turn, get_project_context

SUPPORTED_LANGUAGES = {'python', 'typescript', 'javascript', 'java', 'go', 'rust'}

SYSTEM_PROMPT = """You are an expert software engineer. Generate clean, well-commented, production-ready code.
Always include error handling. Follow language-specific best practices and idioms."""


def handler(event, context):
    try:
        body = json.loads(event.get('body') or '{}')
        request = body.get('request', '').strip()
        language = body.get('language', '').lower().strip()
        user_id = _get_user_id(event)

        if not request:
            return _error(400, 'request is required')
        if not language:
            return _error(400, 'language is required')
        if language not in SUPPORTED_LANGUAGES:
            return _error(400, f'Unsupported language. Supported: {", ".join(sorted(SUPPORTED_LANGUAGES))}')

        # Get session context (last 20 turns)
        session_turns = get_session_context(user_id)
        project_context = get_project_context(user_id, request)

        # Build prompt
        context_section = f'\nProject context:\n{project_context}\n' if project_context else ''
        history_section = _format_history(session_turns)

        prompt = f"""{history_section}{context_section}
Generate {language} code for the following request:
{request}

Return only the code with inline comments. No explanations outside the code."""

        try:
            code = llm_client.complete(prompt, system=SYSTEM_PROMPT, max_tokens=2000)
        except Exception as e:
            return _error(503, f'Code generation failed: {str(e)}. Please clarify your request.')

        # Store turns
        add_turn(user_id, 'user', f'Generate {language}: {request}')
        add_turn(user_id, 'assistant', code[:500])

        return {'statusCode': 200, 'body': json.dumps({
            'language': language,
            'code': code,
            'request': request,
        })}
    except Exception as e:
        return _error(500, str(e))


def _format_history(turns: list) -> str:
    if not turns:
        return ''
    lines = ['Previous conversation:']
    for turn in turns[-6:]:  # Last 3 exchanges
        lines.append(f"{turn.get('role', 'user').upper()}: {turn.get('content', '')[:200]}")
    return '\n'.join(lines) + '\n\n'


def _get_user_id(event):
    claims = (event.get('requestContext') or {}).get('authorizer', {}).get('claims', {})
    return claims.get('sub', 'default-user')


def _error(code, msg):
    return {'statusCode': code, 'body': json.dumps({'error': msg})}
