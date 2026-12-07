# Alert Management Skill

Use this skill to manage alerts, subscriptions, and alert conditions.

## Trigger phrases
- "Subscribe me to [topic]"
- "Show unacknowledged alerts"
- "Mute [topic] for [duration]"
- "List my subscriptions"
- "Acknowledge alert [id]"
- "Create an alert condition for [field] [operator] [value]"

## Actions

### List alerts
GET ${PLATFORM_API_URL}/v1/alerts?status=pending

### Acknowledge alert
PATCH ${PLATFORM_API_URL}/v1/alerts/{id}/ack

### Create subscription
POST ${PLATFORM_API_URL}/v1/subscriptions
Body: {"name": "...", "keyword_expr": "...", "min_score": 0.4}

### List subscriptions
GET ${PLATFORM_API_URL}/v1/subscriptions

### Mute alert condition
PATCH ${PLATFORM_API_URL}/v1/conditions/{id}
Body: {"mute_minutes": <minutes>}

All requests: Authorization: Bearer ${PLATFORM_JWT}

## Response format
- For alerts: count, top 3 most recent with source and score
- For subscriptions: name, keyword expression, enabled status, match count
- Confirm actions taken (e.g. "Subscribed to 'iran AND sanctions'")
