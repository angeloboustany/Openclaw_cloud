# Dev Assistant Skill

Use this skill for code generation, review, and debugging tasks.

## Trigger phrases
- "Write a skill that does X"
- "Generate [language] code for [task]"
- "Review this code: [code]"
- "Debug this error: [error]"
- "Fix this [language] code"

## Actions

### Code generation
POST ${PLATFORM_API_URL}/v1/dev/generate
Body: {"request": "...", "language": "python|typescript|javascript|java|go|rust"}

### Code review
POST ${PLATFORM_API_URL}/v1/dev/review
Body: {"code": "...", "language": "..."}

### Debugging
POST ${PLATFORM_API_URL}/v1/dev/debug
Body: {"code": "...", "error": "...", "language": "..."}

All requests: Authorization: Bearer ${PLATFORM_JWT}

## Response format
- For generation: code block with language tag
- For review: list of issues by severity (error/warning/info), quality score
- For debug: root cause explanation + suggested fix with code snippet
