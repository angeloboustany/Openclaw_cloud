"""POST /v1/research/documents - upload a document (PDF, Markdown, plain text)."""
import json
import uuid
import os
import base64
import boto3
from datetime import datetime, timezone

DOCUMENTS_BUCKET = os.environ.get('DOCUMENTS_BUCKET', 'agartha-documents')
MAX_SIZE_BYTES = 50 * 1024 * 1024  # 50 MB
SUPPORTED_TYPES = {'application/pdf', 'text/markdown', 'text/plain', 'text/x-markdown'}

_s3 = None
_dynamodb = None

def _get_s3():
    global _s3
    if _s3 is None:
        _s3 = boto3.client('s3')
    return _s3

def _get_dynamodb():
    global _dynamodb
    if _dynamodb is None:
        _dynamodb = boto3.resource('dynamodb')
    return _dynamodb


def handler(event, context):
    try:
        content_type = (event.get('headers') or {}).get('content-type', 'text/plain')
        body = event.get('body', '')
        is_base64 = event.get('isBase64Encoded', False)

        if is_base64:
            content = base64.b64decode(body)
        else:
            content = body.encode('utf-8') if isinstance(body, str) else body

        if len(content) > MAX_SIZE_BYTES:
            return _error(413, f'File too large. Maximum size is 50 MB')

        doc_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()
        filename = (event.get('queryStringParameters') or {}).get('filename', f'{doc_id}.txt')
        s3_key = f'documents/{doc_id}/{filename}'

        # Store raw document in S3
        _get_s3().put_object(
            Bucket=DOCUMENTS_BUCKET,
            Key=s3_key,
            Body=content,
            ContentType=content_type,
        )

        # Extract text and chunk for embedding
        text = _extract_text(content, content_type)
        chunks = _chunk_text(text)

        # Store embeddings in OpenSearch
        embedded = _embed_chunks(doc_id, chunks, s3_key)

        return {'statusCode': 201, 'body': json.dumps({
            'doc_id': doc_id,
            'filename': filename,
            's3_key': s3_key,
            'chunks_embedded': embedded,
            'uploaded_at': now,
        })}
    except Exception as e:
        return _error(500, str(e))


def _extract_text(content: bytes, content_type: str) -> str:
    """Extract plain text from document content."""
    if 'pdf' in content_type:
        # In production: use PyPDF2 or pdfplumber
        return content.decode('utf-8', errors='ignore')
    return content.decode('utf-8', errors='ignore')


def _chunk_text(text: str, chunk_size: int = 500, overlap: int = 50) -> list:
    """Split text into overlapping chunks for embedding."""
    words = text.split()
    chunks = []
    for i in range(0, len(words), chunk_size - overlap):
        chunk = ' '.join(words[i:i + chunk_size])
        if chunk:
            chunks.append(chunk)
    return chunks[:200]  # Max 200 chunks per document


def _embed_chunks(doc_id: str, chunks: list, s3_key: str) -> int:
    """Generate embeddings for each chunk and store in OpenSearch."""
    from lambdas.shared import llm_client
    from lambdas.shared.opensearch_client import upsert_embedding

    embedded = 0
    for i, chunk in enumerate(chunks):
        try:
            embedding = llm_client.embed(chunk)
            upsert_embedding(
                f'{doc_id}-chunk-{i}',
                embedding,
                {
                    'node_type': 'document_chunk',
                    'doc_id': doc_id,
                    'chunk_index': i,
                    'text_snippet': chunk[:200],
                    's3_key': s3_key,
                }
            )
            embedded += 1
        except Exception as e:
            print(f'Error embedding chunk {i}: {e}')

    return embedded


def _error(code, msg):
    return {'statusCode': code, 'body': json.dumps({'error': msg})}
