"""POST /v1/dev/debug - AI-powered debugging assistance."""
import json
import os
from lambdas.shared import llm_client

SYSTEM_PROMPT = """You are an expert debugger. Analyze code and error messages to identify root causes and provide fixes.
Always respond with valid JSON only."""

DEBUG_PROMPT = """Debug the following {language} code that produces this error:

Error:
{error}

Code:
```{language}
{code}
```

Return a JSON object with this exact structure:
{{
  "root_cause": "<clear explanation of why the error occurs>",
  "fixes": [
    {{"description": "<what to change>", "code_snippet": "<fixed code or null>"}}
  ],
  "explanation": "<detailed technical explanation>"
}}"""


def handler(event, context):
    try:
        body = json.loads(event.get('body') or '{}')
        code = body.get('code', '').strip()
        error_msg = body.get('error', '').strip()
        language = body.get('language', 'python').lower()

        if not code:
            return _error(400, 'code is required')
        if not error_msg:
            return _error(400, 'error message is required')

        prompt = DEBUG_PROMPT.format(
            language=language,
            error=error_msg[:500],
            code=code[:3000]
        )

        try:
            result = llm_client.complete_json(prompt, system=SYSTEM_PROMPT, max_tokens=1500)
        except Exception as e:
            return _error(503, f'Debug analysis failed: {str(e)}')

        fixes = result.get('fixes', [])
        if not fixes:
            return _error(422, 'Could not determine fixes. Please provide more context.')

        return {'statusCode': 200, 'body': json.dumps({
            'root_cause': result.get('root_cause', ''),
            'fixes': fixes,
            'explanation': result.get('explanation', ''),
        })}
    except Exception as e:
        return _error(500, str(e))


def _error(code, msg):
    return {'statusCode': code, 'body': json.dumps({'error': msg})}
