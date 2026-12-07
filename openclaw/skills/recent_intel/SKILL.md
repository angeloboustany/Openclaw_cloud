# Recent Intel Skill

Use this skill when the user asks what's new, recent, or latest on a topic or subscription.

## Trigger phrases
- "What's new on [topic]?"
- "Latest intel on [subject]"
- "What came in since [time]?"
- "Recent news about [topic]"
- "Show me today's alerts"

## Action
Call GET ${PLATFORM_API_URL}/v1/intel/recent with Authorization: Bearer ${PLATFORM_JWT}

Query parameters:
- `topic`: the topic or keyword from the user's request
- `since`: ISO timestamp if user specifies a time range (e.g. "since yesterday" = 24h ago)
- `limit`: 10 (default)

## Response format
List items as:
- Title + source
- Relevance score
- Key entities extracted
- Time ingested

Group by subscription if multiple subscriptions matched.
