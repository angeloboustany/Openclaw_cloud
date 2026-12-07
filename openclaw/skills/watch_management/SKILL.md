# Watch Management Skill

Use this skill to create, list, enable/disable Watches on Knowledge Graph nodes, and view Watch history.

## Trigger phrases
- "Watch NVIDIA"
- "Watch Jensen Huang when ACQUIRED relationship is added"
- "Show my active watches"
- "What triggered my NVIDIA watch?"
- "Stop watching [entity]"
- "Watch [entity] when [condition]"

## Actions

### Create watch
POST ${PLATFORM_API_URL}/v1/watches
Body: {
  "name": "Watch NVIDIA",
  "target_node_ids": ["<neptune-node-id>"],
  "condition": {"type": "relationship_type", "value": "ACQUIRED"}
}

Note: To find the node ID for an entity, first use the Intel Query skill to look up the entity, then use its node_id.

### List watches
GET ${PLATFORM_API_URL}/v1/watches

### Enable/disable watch
PATCH ${PLATFORM_API_URL}/v1/watches/{id}
Body: {"enabled": true|false}

### Watch history
GET ${PLATFORM_API_URL}/v1/watches/{id}/history

### Delete watch
DELETE ${PLATFORM_API_URL}/v1/watches/{id}

All requests: Authorization: Bearer ${PLATFORM_JWT}

## Response format
- For list: watch name, target nodes, condition (if any), trigger count, last triggered
- For history: last 5 triggers with timestamp and triggering intel item
- Confirm create/delete/enable/disable actions
