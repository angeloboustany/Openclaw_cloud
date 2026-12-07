# Feed Management Skill

Use this skill to add, remove, and inspect Intel_Feeds and Subscriptions.

## Trigger phrases
- "What sources are we tracking for [topic]?"
- "Add a [source] RSS feed for [topic]"
- "Remove feed [name]"
- "List all feeds"
- "Show feed metrics"
- "How many items came in from [source]?"

## Actions

### List feeds
GET ${PLATFORM_API_URL}/v1/feeds

### Add feed
POST ${PLATFORM_API_URL}/v1/feeds
Body: {"name": "...", "source_type": "rss|rest|webhook", "url": "...", "poll_interval": 300}

### Remove feed
DELETE ${PLATFORM_API_URL}/v1/feeds/{id}

### Feed metrics
GET ${PLATFORM_API_URL}/v1/metrics/feeds

All requests: Authorization: Bearer ${PLATFORM_JWT}

## Response format
- For list: feed name, type, URL, enabled status, poll interval
- For metrics: received/stored/discarded counts and store rate per feed
- Confirm add/remove actions
