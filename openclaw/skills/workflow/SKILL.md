# Workflow Skill

Use this skill to create, trigger, and monitor automation workflows.

## Trigger phrases
- "Schedule a daily briefing on [topics] at [time]"
- "What workflows are running?"
- "Create a workflow that does X"
- "Run workflow [name]"
- "Show workflow execution history"

## Actions

### List workflows
GET ${PLATFORM_API_URL}/v1/workflows

### Trigger workflow
POST ${PLATFORM_API_URL}/v1/workflows/{id}/run
Body: {"inputs": {}}

### Get execution history
GET ${PLATFORM_API_URL}/v1/workflows/{id}/executions

All requests: Authorization: Bearer ${PLATFORM_JWT}

## Response format
- For list: workflow name, schedule (if any), last run status, last run time
- For trigger: execution ID, steps queued
- For history: last 5 runs with status, duration, any errors
