"""
Normalized intel item schema - the standard format every connector must produce.
"""
import hashlib
import uuid as _uuid
from datetime import datetime, timezone
from typing import Optional
from pydantic import BaseModel, model_validator


class NormalizedItem(BaseModel):
    """Standard intel item produced by all connectors."""
    feed_id: str
    source_url: str
    title: str
    body: str
    published_at: str
    content_hash: str = ''
    item_id: str = ''

    @model_validator(mode='after')
    def ensure_hash_and_id(self):
        if not self.content_hash:
            raw = f"{self.source_url}{self.title}{self.body}"
            self.content_hash = hashlib.sha256(raw.encode('utf-8')).hexdigest()
        if not self.item_id:
            self.item_id = str(_uuid.uuid4())
        return self

    def to_sqs_message(self) -> str:
        return self.model_dump_json()

    @classmethod
    def from_rss_entry(cls, entry: dict, feed_id: str) -> 'NormalizedItem':
        """Create a NormalizedItem from a feedparser RSS entry."""
        title = entry.get('title', '')
        body = entry.get('summary', '') or (entry.get('content') or [{}])[0].get('value', '')
        link = entry.get('link', '')
        published = entry.get('published', datetime.now(timezone.utc).isoformat())
        return cls(
            feed_id=feed_id,
            source_url=link,
            title=title,
            body=body,
            published_at=str(published),
        )

    @classmethod
    def from_rest_response(cls, data: dict, feed_id: str, field_mapping: dict) -> 'NormalizedItem':
        """Create a NormalizedItem from a REST API response using a field mapping."""
        def get_field(key: str, default: str = '') -> str:
            source_key = field_mapping.get(key, key)
            keys = source_key.split('.')
            val = data
            for k in keys:
                val = val.get(k, default) if isinstance(val, dict) else default
            return str(val) if val else default

        return cls(
            feed_id=feed_id,
            source_url=get_field('source_url'),
            title=get_field('title'),
            body=get_field('body'),
            published_at=get_field('published_at', datetime.now(timezone.utc).isoformat()),
        )
