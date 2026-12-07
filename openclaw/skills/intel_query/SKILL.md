# Intel Query Skill

Use this skill when the user asks about an entity, person, organization, location, topic, or event in the knowledge graph. Also use it for relationship traversal questions like "how is X connected to Y".

## Trigger phrases
- "What do we know about [entity]?"
- "Tell me about [person/org/topic]"
- "How is X connected to Y?"
- "Show me everything on [topic]"
- "What's in the graph about [subject]?"

## Action
Call POST ${PLATFORM_API_URL}/v1/ontology/query with Authorization: Bearer ${PLATFORM_JWT}

Request body:
```json
{
  "type": "semantic",
  "query": "<user's entity or topic>",
  "hop_depth": 2,
  "top_k": 10
}
```

## Response format
Present results as:
- Entity name, type, confidence score
- Key relationships (2-3 most important)
- Last seen timestamp
- Source count

Keep response under 200 words unless user asks for detail.
