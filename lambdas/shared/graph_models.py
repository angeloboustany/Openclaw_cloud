from dataclasses import dataclass, field
from typing import List, Optional
from datetime import datetime


@dataclass
class GraphNode:
    id: str
    label: str  # Entity, Event, Intel_Item, Source
    properties: dict = field(default_factory=dict)


@dataclass
class Entity(GraphNode):
    type: str = ''  # person | organization | topic | event | location | document | action
    name: str = ''
    aliases: List[str] = field(default_factory=list)
    source_url: str = ''
    ingested_at: str = ''
    confidence: float = 0.0
    embedding_id: str = ''
    retained_until: str = ''
    last_seen: str = ''


@dataclass
class Event(GraphNode):
    name: str = ''
    status: str = 'active'  # active | resolved | monitoring
    first_seen: str = ''
    last_updated: str = ''
    confidence: float = 0.0
    source_count: int = 0
    embedding_id: str = ''
    retained_until: str = ''


@dataclass
class IntelItem(GraphNode):
    feed_id: str = ''
    source_url: str = ''
    content_hash: str = ''
    title: str = ''
    summary: str = ''
    ingested_at: str = ''
    relevance_score: float = 0.0
    s3_key: str = ''
    retained_until: str = ''


@dataclass
class GraphEdge:
    id: str
    label: str  # INVOLVES, HAS_SOURCE, RELATED_TO, WORKS_FOR, etc.
    from_id: str
    to_id: str
    source_url: str = ''
    ingested_at: str = ''
    confidence: float = 0.0
