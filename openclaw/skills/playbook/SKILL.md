# Playbook Skill

Use this skill to list, trigger, or create playbooks.

## Trigger phrases
- "Run playbook [name] on this alert"
- "What playbooks do I have for [topic]?"
- "Trigger playbook [id]"
- "List my playbooks"
- "Create a playbook that does X then Y"

## Actions

### List playbooks
GET ${PLATFORM_API_URL}/v1/playbooks

### Trigger playbook manually
POST ${PLATFORM_API_URL}/v1/playbooks/{id}/run
Body: {"context": {"alert_id": "...", "summary": "..."}}

### Get playbook execution history
GET ${PLATFORM_API_URL}/v1/playbooks/{id}/executions

All requests: Authorization: Bearer ${PLATFORM_JWT}

## Response format
- For list: playbook name, version, action count, last executed
- For trigger: execution ID, status, actions queued
- For history: last 5 executions with status and duration
