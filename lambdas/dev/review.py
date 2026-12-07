"""POST /v1/dev/review - AI-powered code review."""
import json
import os
from lambdas.shared import llm_client

SYSTEM_PROMPT = """You are a senior code reviewer. Analyze code for bugs, security issues, performance problems, and style.
Always respond with valid JSON only."""

REVIEW_PROMPT = """Review the following {language} code and return a JSON object with this exact structure:
{{
  "issues": [
    {{"severity": "error|warning|info", "line": <line_number_or_null>, "message": "<issue description>", "suggestion": "<fix suggestion>"}}
  ],
  "quality_score": <0-100>,
  "summary": "<brief overall assessment>"
}}

Code to review:
```{language}
{code}
```"""


def handler(event, context):
    try:
        body = json.loads(event.get('body') or '{}')
        code = body.get('code', '').strip()
        language = body.get('language', 'python').lower()

        if not code:
            return _error(400, 'code is required')

        prompt = REVIEW_PROMPT.format(language=language, code=code[:4000])

        try:
            result = llm_client.complete_json(prompt, system=SYSTEM_PROMPT, max_tokens=1500)
        except Exception as e:
            return _error(503, f'Code review failed: {str(e)}')

        # Validate and normalize response
        issues = result.get('issues', [])
        quality_score = max(0, min(100, int(result.get('quality_score', 70))))

        return {'statusCode': 200, 'body': json.dumps({
            'issues': issues,
            'quality_score': quality_score,
            'summary': result.get('summary', ''),
            'issue_count': len(issues),
        })}
    except Exception as e:
        return _error(500, str(e))


def _error(code, msg):
    return {'statusCode': code, 'body': json.dumps({'error': msg})}
