"""
Extractor Lambda - SQS-triggered.
Uses an LLM to extract typed nodes and edges from filtered intel items.
Produces a graph fragment forwarded to the Graph Linker queue.
"""
import json
import os
import uuid
from datetime import datetime, timezone
from typing import List
from pydantic import BaseModel
from lambdas.shared import llm_client

GRAPH_LINKER_QUEUE_URL = os.environ.get('GRAPH_LINKER_QUEUE_URL', '')

import boto3
sqs = None

def _get_sqs():
    global sqs
    if sqs is None:
        import boto3 as _boto3
        sqs = _boto3.client('sqs')
    return sqs

VALID_NODE_TYPES = {'person', 'organization', 'location', 'topic', 'event', 'action'}
VALID_EDGE_TYPES = {
    'WORKS_FOR', 'LOCATED_IN', 'INVOLVES', 'HAS_SOURCE', 'RELATED_TO',
    'ACQUIRED', 'SANCTIONED', 'MENTIONED_WITH', 'CAUSED_BY', 'PART_OF',
    'TARGETS', 'IMPOSED_BY', 'AFFILIATED_WITH'
}

EXTRACTION_SYSTEM = """You are an intelligence analyst extracting structured knowledge from news and intelligence reports.
Extract entities, events, and relationships as a knowledge graph fragment.
Always respond with valid JSON only: no markdown, no explanation."""

EXTRACTION_PROMPT = """Extract all entities, events, and relationships from the following text.

Text:
{text}

Respond with a JSON object in this exact format:
{{
  "nodes": [
    {{
      "id": "unique_slug_id",
      "type": "person|organization|location|topic|event|action",
      "name": "canonical name",
      "aliases": ["alternative name 1", "alternative name 2"]
    }}
  ],
  "edges": [
    {{
      "source_id": "node_id",
      "target_id": "node_id",
      "type": "RELATIONSHIP_TYPE",
      "confidence": 0.9
    }}
  ]
}}

Node types: person, organization, location, topic, event, action
Edge types: WORKS_FOR, LOCATED_IN, INVOLVES, ACQUIRED, SANCTIONED, TARGETS, IMPOSED_BY, AFFILIATED_WITH, CAUSED_BY, PART_OF, MENTIONED_WITH

Rules:
- Use snake_case slugs for node IDs (e.g., "us_treasury", "iran_sanctions_2026")
- Only include entities clearly mentioned in the text
- Confidence is 0.0-1.0 based on how explicitly the relationship is stated
- Deduplicate: if the same entity appears multiple times, use one node"""


class ExtractedNode(BaseModel):
    id: str
    type: str
    name: str
    aliases: List[str] = []


class ExtractedEdge(BaseModel):
    source_id: str
    target_id: str
    type: str
    confidence: float = 0.8


class GraphFragment(BaseModel):
    nodes: List[ExtractedNode] = []
    edges: List[ExtractedEdge] = []


def handler(event, context):
    results = {'processed': 0, 'extracted': 0, 'errors': 0}

    for record in event.get('Records', []):
        try:
            item_data = json.loads(record['body'])
            fragment = _extract(item_data)
            _forward_to_graph_linker(item_data, fragment)
            results['processed'] += 1
            results['extracted'] += len(fragment.nodes)
        except Exception as e:
            print(f'Extractor error: {e}')
            results['errors'] += 1
            raise  # Re-raise for SQS DLQ

    return results


def _extract(item_data: dict) -> GraphFragment:
    """Extract a graph fragment from an intel item using the LLM."""
    title = item_data.get('title', '')
    body = item_data.get('body', '')
    text = f"{title}\n\n{body}"[:4000]  # Limit to avoid token overflow

    prompt = EXTRACTION_PROMPT.format(text=text)

    try:
        raw = llm_client.complete_json(prompt, system=EXTRACTION_SYSTEM, max_tokens=1500)
    except Exception as e:
        print(f'LLM extraction failed: {e}')
        return GraphFragment()

    nodes = []
    for n in raw.get('nodes', []):
        node_type = n.get('type', 'topic').lower()
        if node_type not in VALID_NODE_TYPES:
            node_type = 'topic'
        nodes.append(ExtractedNode(
            id=_sanitize_id(n.get('id', str(uuid.uuid4()))),
            type=node_type,
            name=n.get('name', ''),
            aliases=n.get('aliases', []),
        ))

    edges = []
    node_ids = {n.id for n in nodes}
    for e in raw.get('edges', []):
        edge_type = e.get('type', 'MENTIONED_WITH').upper()
        if edge_type not in VALID_EDGE_TYPES:
            edge_type = 'MENTIONED_WITH'
        src = _sanitize_id(e.get('source_id', ''))
        tgt = _sanitize_id(e.get('target_id', ''))
        if src in node_ids and tgt in node_ids:
            edges.append(ExtractedEdge(
                source_id=src,
                target_id=tgt,
                type=edge_type,
                confidence=float(e.get('confidence', 0.8)),
            ))

    return GraphFragment(nodes=nodes, edges=edges)


def _sanitize_id(raw_id: str) -> str:
    """Sanitize a node ID to a safe slug."""
    import re
    return re.sub(r'[^a-z0-9_\-]', '_', raw_id.lower().strip())[:64]


def _forward_to_graph_linker(item_data: dict, fragment: GraphFragment):
    """Forward the item + graph fragment to the Graph Linker queue."""
    feed_id = item_data.get('feed_id', 'unknown')
    content_hash = item_data.get('content_hash', str(uuid.uuid4()))
    payload = {
        'item': item_data,
        'fragment': fragment.model_dump(),
        'extracted_at': datetime.now(timezone.utc).isoformat(),
    }
    _get_sqs().send_message(
        QueueUrl=GRAPH_LINKER_QUEUE_URL,
        MessageBody=json.dumps(payload),
        MessageGroupId=feed_id,
        MessageDeduplicationId=f'extracted-{content_hash}',
    )
