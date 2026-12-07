# Pipeline Management Skill

Use this skill to configure and inspect the entire intel ingestion pipeline (connectors, filters, subscriptions, and alert conditions). This is the primary interface for managing what Agartha monitors.

## Trigger phrases
- "Add a Reuters RSS connector for Middle East news"
- "Set my Iran sanctions filter threshold to 0.7"
- "Show me the pipeline status"
- "Remove the [feed] connector"
- "Create an alert condition when relevance_score > 0.8"
- "What's the pipeline doing right now?"
- "How many items were discarded today?"

## Actions

### Pipeline status (feeds + metrics)
GET ${PLATFORM_API_URL}/v1/metrics/feeds

### Add connector (feed)
POST ${PLATFORM_API_URL}/v1/feeds
Body: {"name": "...", "source_type": "rss|rest|webhook", "url": "...", "poll_interval": 300, "tags": [...]}

### Update subscription threshold
PATCH ${PLATFORM_API_URL}/v1/subscriptions/{id}
Body: {"min_score": 0.7}

### Create alert condition
POST ${PLATFORM_API_URL}/v1/conditions
Body: {"name": "...", "target_field": "relevance_score", "operator": "gt", "threshold": "0.8", "eval_frequency": 60}

### List conditions
GET ${PLATFORM_API_URL}/v1/conditions

All requests: Authorization: Bearer ${PLATFORM_JWT}

## Response format
- For status: table of feeds with received/stored/discarded counts
- For changes: confirm action taken with details
- For conditions: name, operator, threshold, enabled status
