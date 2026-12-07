"""
Retention Lambda - scheduled daily by EventBridge.
Purges entities and relationships past their retained_until timestamp
from Neptune and OpenSearch.
"""
import os
from datetime import datetime, timezone

NEPTUNE_ENDPOINT = os.environ.get('NEPTUNE_ENDPOINT', '')


def handler(event, context):
    """Purge expired entities from Neptune and OpenSearch."""
    if not NEPTUNE_ENDPOINT:
        print('Neptune endpoint not configured; skipping retention purge')
        return {'purged': 0}

    now = datetime.now(timezone.utc).isoformat()
    purged = 0

    try:
        from lambdas.shared.neptune_client import get_traversal
        from lambdas.shared.opensearch_client import delete_embedding

        g = get_traversal()

        # Find all nodes with retained_until in the past
        expired = g.V().has('retained_until', __.lt(now)).id_().toList()

        for node_id in expired:
            try:
                g.V(node_id).drop().iterate()
                delete_embedding(str(node_id))
                purged += 1
            except Exception as e:
                print(f'Error purging node {node_id}: {e}')

        print(f'Retention purge complete: {purged} nodes removed')
    except Exception as e:
        print(f'Retention purge failed: {e}')

    return {'purged': purged, 'run_at': now}
