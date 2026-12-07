"""
Graph Linker Lambda - SQS-triggered.
Resolves each extracted node against the existing Knowledge Graph using
vector similarity (OpenSearch) + LLM confirmation, then upserts nodes/edges into Neptune.
"""
import json
import os
import uuid
from datetime import datetime, timezone
from lambdas.shared import llm_client
from lambdas.shared.opensearch_client import cosine_search, upsert_embedding
from lambdas.shared.neptune_client import upsert_node, upsert_edge, node_exists
from lambdas.shared.graph_models import GraphNode, GraphEdge

GRAPH_WRITER_QUEUE_URL = os.environ.get('GRAPH_WRITER_QUEUE_URL', '')
SIMILARITY_THRESHOLD = float(os.environ.get('NODE_SIMILARITY_THRESHOLD', '0.85'))

import boto3
sqs = boto3.client('sqs')

IDENTITY_SYSTEM = "You are a knowledge graph expert. Determine if two entity descriptions refer to the same real-world entity."
IDENTITY_PROMPT = """Do these two entities refer to the same real-world entity?

Entity A: {name_a} (type: {type_a}, aliases: {aliases_a})
Entity B: {name_b} (type: {type_b}, aliases: {aliases_b})

Answer with JSON only: {{"same_entity": true/false, "confidence": 0.0-1.0, "reason": "brief explanation"}}"""


def handler(event, context):
    results = {'processed': 0, 'nodes_resolved': 0, 'edges_written': 0, 'errors': 0}

    for record in event.get('Records', []):
        try:
            payload = json.loads(record['body'])
            item_data = payload['item']
            fragment = payload['fragment']

            resolved_nodes = _resolve_nodes(fragment.get('nodes', []), item_data)
            _write_edges(fragment.get('edges', []), resolved_nodes, item_data)

            results['processed'] += 1
            results['nodes_resolved'] += len(resolved_nodes)
            results['edges_written'] += len(fragment.get('edges', []))

            _forward_to_graph_writer(item_data, resolved_nodes)

        except Exception as e:
            print(f'Graph Linker error: {e}')
            results['errors'] += 1
            raise

    return results


def _resolve_nodes(extracted_nodes: list, item_data: dict) -> dict:
    """
    Resolve each extracted node to an existing Neptune node or create a new one.
    Returns a mapping of extracted_id -> neptune_node_id.
    """
    id_mapping = {}
    now = datetime.now(timezone.utc).isoformat()
    relevance_score = float(item_data.get('relevance_score', 0.5))
    source_url = item_data.get('source_url', '')

    for node in extracted_nodes:
        extracted_id = node.get('id', '')
        name = node.get('name', '')
        node_type = node.get('type', 'topic')
        aliases = node.get('aliases', [])

        if not name:
            continue

        # Step 1: Generate embedding for this node
        embed_text = f"{node_type}: {name}. Aliases: {', '.join(aliases)}"
        try:
            embedding = llm_client.embed(embed_text)
        except Exception as e:
            print(f'Embedding failed for {name}: {e}')
            # Fall back to creating a new node without similarity check
            neptune_id = _create_new_node(node, item_data, now, relevance_score, source_url)
            id_mapping[extracted_id] = neptune_id
            continue

        # Step 2: Search OpenSearch for similar existing nodes
        candidates = cosine_search(embedding, top_k=5, node_type=node_type)

        # Step 3: LLM confirmation for top candidate
        matched_neptune_id = None
        for candidate in candidates:
            if candidate.get('score', 0) < SIMILARITY_THRESHOLD:
                break
            confirmed = _confirm_same_entity(node, candidate)
            if confirmed:
                matched_neptune_id = candidate.get('neptune_node_id')
                break

        if matched_neptune_id:
            # Step 4a: Update existing node
            _update_existing_node(matched_neptune_id, relevance_score, now, source_url)
            # Update embedding in OpenSearch
            upsert_embedding(matched_neptune_id, embedding, {
                'node_type': node_type,
                'name': name,
                'aliases': aliases,
                'last_seen': now,
            })
            id_mapping[extracted_id] = matched_neptune_id
        else:
            # Step 4b: Create new node
            neptune_id = _create_new_node(node, item_data, now, relevance_score, source_url)
            upsert_embedding(neptune_id, embedding, {
                'node_type': node_type,
                'name': name,
                'aliases': aliases,
                'ingested_at': now,
            })
            id_mapping[extracted_id] = neptune_id

    return id_mapping


def _confirm_same_entity(extracted_node: dict, candidate: dict) -> bool:
    """Use LLM to confirm if extracted node and candidate are the same entity."""
    try:
        prompt = IDENTITY_PROMPT.format(
            name_a=extracted_node.get('name', ''),
            type_a=extracted_node.get('type', ''),
            aliases_a=extracted_node.get('aliases', []),
            name_b=candidate.get('name', ''),
            type_b=candidate.get('node_type', ''),
            aliases_b=candidate.get('aliases', []),
        )
        result = llm_client.complete_json(prompt, system=IDENTITY_SYSTEM, max_tokens=200)
        return result.get('same_entity', False) and result.get('confidence', 0) >= 0.7
    except Exception as e:
        print(f'Identity confirmation failed: {e}')
        return False


def _create_new_node(node: dict, item_data: dict, now: str,
                     relevance_score: float, source_url: str) -> str:
    """Create a new Neptune node and return its ID."""
    neptune_id = str(uuid.uuid4())
    graph_node = GraphNode(
        id=neptune_id,
        node_type=node.get('type', 'topic'),
        name=node.get('name', ''),
        aliases=node.get('aliases', []),
        source_url=source_url,
        ingested_at=now,
        confidence=relevance_score,
        last_seen=now,
    )
    upsert_node(graph_node)
    return neptune_id


def _update_existing_node(neptune_id: str, relevance_score: float,
                          now: str, source_url: str):
    """Update an existing Neptune node with new evidence."""
    from lambdas.shared.neptune_client import get_traversal
    try:
        g = get_traversal()
        # Update last_seen and recalculate confidence as rolling average
        g.V(neptune_id)\
            .property('last_seen', now)\
            .property('source_url', source_url)\
            .iterate()
    except Exception as e:
        print(f'Error updating node {neptune_id}: {e}')


def _write_edges(extracted_edges: list, id_mapping: dict, item_data: dict):
    """Write resolved edges to Neptune."""
    now = datetime.now(timezone.utc).isoformat()
    source_url = item_data.get('source_url', '')
    relevance_score = float(item_data.get('relevance_score', 0.5))

    for edge in extracted_edges:
        src_extracted = edge.get('source_id', '')
        tgt_extracted = edge.get('target_id', '')
        src_neptune = id_mapping.get(src_extracted)
        tgt_neptune = id_mapping.get(tgt_extracted)

        if not src_neptune or not tgt_neptune:
            continue

        graph_edge = GraphEdge(
            id=str(uuid.uuid4()),
            source_id=src_neptune,
            target_id=tgt_neptune,
            edge_type=edge.get('type', 'MENTIONED_WITH'),
            source_url=source_url,
            ingested_at=now,
            confidence=float(edge.get('confidence', relevance_score)),
        )
        try:
            upsert_edge(graph_edge)
        except Exception as e:
            print(f'Error writing edge {src_neptune}->{tgt_neptune}: {e}')


def _forward_to_graph_writer(item_data: dict, resolved_nodes: dict):
    """Forward item + resolved node IDs to the Graph Writer queue."""
    feed_id = item_data.get('feed_id', 'unknown')
    content_hash = item_data.get('content_hash', str(uuid.uuid4()))
    payload = {
        'item': item_data,
        'resolved_node_ids': list(resolved_nodes.values()),
        'linked_at': datetime.now(timezone.utc).isoformat(),
    }
    sqs.send_message(
        QueueUrl=GRAPH_WRITER_QUEUE_URL,
        MessageBody=json.dumps(payload),
        MessageGroupId=feed_id,
        MessageDeduplicationId=f'linked-{content_hash}',
    )
