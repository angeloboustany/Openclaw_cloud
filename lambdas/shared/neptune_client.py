import os
import json
from typing import Optional, List, Dict, Any
from gremlin_python.driver import client, serializer
from gremlin_python.driver.driver_remote_connection import DriverRemoteConnection
from gremlin_python.process.anonymous_traversal import traversal
from gremlin_python.process.graph_traversal import __
from gremlin_python.process.traversal import T, Cardinality

NEPTUNE_ENDPOINT = os.environ.get('NEPTUNE_ENDPOINT', 'localhost')
NEPTUNE_PORT = os.environ.get('NEPTUNE_PORT', '8182')


def get_connection():
    endpoint = f'wss://{NEPTUNE_ENDPOINT}:{NEPTUNE_PORT}/gremlin'
    return DriverRemoteConnection(endpoint, 'g')


def upsert_node(node_id: str, label: str, properties: dict) -> bool:
    """Upsert a node - create if not exists, update properties if exists."""
    conn = get_connection()
    try:
        g = traversal().withRemote(conn)
        t = g.V(node_id)
        if not t.hasNext():
            t = g.addV(label).property(T.id, node_id)
        else:
            t = g.V(node_id)
        for key, value in properties.items():
            t = t.property(Cardinality.single, key, value)
        t.next()
        return True
    finally:
        conn.close()


def upsert_edge(edge_id: str, label: str, from_id: str, to_id: str, properties: dict = None) -> bool:
    """Upsert an edge between two nodes."""
    conn = get_connection()
    try:
        g = traversal().withRemote(conn)
        existing = g.E(edge_id).toList()
        if not existing:
            t = g.V(from_id).addE(label).to(__.V(to_id)).property(T.id, edge_id)
            if properties:
                for key, value in (properties or {}).items():
                    t = t.property(key, value)
            t.next()
        return True
    finally:
        conn.close()


def query_traversal(gremlin_query: str) -> List[Any]:
    """Execute a raw Gremlin query string."""
    gremlin_client = client.Client(
        f'wss://{NEPTUNE_ENDPOINT}:{NEPTUNE_PORT}/gremlin',
        'g',
        message_serializer=serializer.GraphSONSerializersV2d0()
    )
    try:
        result = gremlin_client.submit(gremlin_query).all().result()
        return result
    finally:
        gremlin_client.close()


def get_neighbours(node_id: str, hop_depth: int = 2) -> List[dict]:
    """Get all nodes reachable within hop_depth from node_id."""
    conn = get_connection()
    try:
        g = traversal().withRemote(conn)
        results = g.V(node_id).repeat(__.both().simplePath()).times(hop_depth).dedup().valueMap(True).toList()
        return [dict(r) for r in results]
    finally:
        conn.close()


def delete_node(node_id: str) -> bool:
    """Delete a node and all its incident edges."""
    conn = get_connection()
    try:
        g = traversal().withRemote(conn)
        g.V(node_id).drop().iterate()
        return True
    finally:
        conn.close()


def node_exists(node_id: str) -> bool:
    conn = get_connection()
    try:
        g = traversal().withRemote(conn)
        return g.V(node_id).hasNext()
    finally:
        conn.close()
