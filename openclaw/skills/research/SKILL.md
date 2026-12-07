# Research Skill

Use this skill to trigger deep research on a topic and optionally add findings to the knowledge graph.

## Trigger phrases
- "Deep dive on [topic]"
- "Research [subject] and add to ontology"
- "Find everything about [topic]"
- "Research history"
- "Upload document [filename]"

## Actions

### Submit research query
POST ${PLATFORM_API_URL}/v1/research/query
Body: {"query": "<user's research topic>"}

### Get research history
GET ${PLATFORM_API_URL}/v1/research/history

All requests: Authorization: Bearer ${PLATFORM_JWT}

## Response format
- Synthesized summary (2-3 paragraphs)
- Key sources cited with [1], [2] notation
- Entities added to knowledge graph (if any)
- Confidence note if sources are limited
