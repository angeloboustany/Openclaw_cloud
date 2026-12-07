"""
LLM client abstraction - supports AWS Bedrock (primary), Anthropic, and OpenAI.
Set LLM_PROVIDER env var to: 'bedrock' | 'anthropic' | 'openai'
Default is 'bedrock' for AWS-native deployments.
"""
import json
import os
import time
from typing import Optional

LLM_PROVIDER = os.environ.get('LLM_PROVIDER', 'bedrock')
LLM_MODEL = os.environ.get('LLM_MODEL', 'anthropic.claude-3-5-sonnet-20241022-v2:0')
EMBED_MODEL = os.environ.get('EMBED_MODEL', 'amazon.titan-embed-text-v2:0')
AWS_REGION = os.environ.get('AWS_REGION', 'us-east-1')
MAX_RETRIES = 2
RETRY_DELAY = 2.0

_bedrock_client = None
_bedrock_runtime = None


def _get_bedrock_runtime():
    global _bedrock_runtime
    if _bedrock_runtime is None:
        import boto3
        _bedrock_runtime = boto3.client('bedrock-runtime', region_name=AWS_REGION)
    return _bedrock_runtime


def complete(prompt: str, system: Optional[str] = None, max_tokens: int = 2048) -> str:
    """
    Send a completion request to the configured LLM.
    Returns the response text. Retries up to MAX_RETRIES times on failure.
    """
    last_error = None
    for attempt in range(MAX_RETRIES + 1):
        try:
            if LLM_PROVIDER == 'bedrock':
                return _bedrock_complete(prompt, system, max_tokens)
            elif LLM_PROVIDER == 'anthropic':
                return _anthropic_complete(prompt, system, max_tokens)
            else:
                return _openai_complete(prompt, system, max_tokens)
        except Exception as e:
            last_error = e
            if attempt < MAX_RETRIES:
                time.sleep(RETRY_DELAY * (attempt + 1))
    raise RuntimeError(f'LLM request failed after {MAX_RETRIES + 1} attempts: {last_error}')


def complete_json(prompt: str, system: Optional[str] = None, max_tokens: int = 2048) -> dict:
    """Send a completion request and parse the response as JSON."""
    raw = complete(prompt, system, max_tokens)
    text = raw.strip()
    if text.startswith('```'):
        lines = text.split('\n')
        text = '\n'.join(lines[1:-1]) if len(lines) > 2 else text
    return json.loads(text)


def embed(text: str) -> list:
    """Generate a vector embedding for the given text. Returns a list of floats."""
    if LLM_PROVIDER == 'bedrock':
        return _bedrock_embed(text)
    return _openai_embed(text)


# Bedrock

def _bedrock_complete(prompt: str, system: Optional[str], max_tokens: int) -> str:
    """Call Claude via AWS Bedrock using the Messages API."""
    client = _get_bedrock_runtime()
    messages = [{'role': 'user', 'content': prompt}]
    body = {
        'anthropic_version': 'bedrock-2023-05-31',
        'max_tokens': max_tokens,
        'messages': messages,
    }
    if system:
        body['system'] = system

    response = client.invoke_model(
        modelId=LLM_MODEL,
        body=json.dumps(body),
        contentType='application/json',
        accept='application/json',
    )
    result = json.loads(response['body'].read())
    return result['content'][0]['text']


def _bedrock_embed(text: str) -> list:
    """Generate embeddings using Amazon Titan Embed via Bedrock."""
    client = _get_bedrock_runtime()
    body = {'inputText': text[:8000]}
    response = client.invoke_model(
        modelId=EMBED_MODEL,
        body=json.dumps(body),
        contentType='application/json',
        accept='application/json',
    )
    result = json.loads(response['body'].read())
    return result['embedding']


# Anthropic (fallback)

def _anthropic_complete(prompt: str, system: Optional[str], max_tokens: int) -> str:
    import anthropic
    client = anthropic.Anthropic(api_key=os.environ['ANTHROPIC_API_KEY'])
    messages = [{'role': 'user', 'content': prompt}]
    kwargs = {
        'model': os.environ.get('LLM_MODEL', 'claude-3-5-sonnet-20241022'),
        'max_tokens': max_tokens,
        'messages': messages,
    }
    if system:
        kwargs['system'] = system
    response = client.messages.create(**kwargs)
    return response.content[0].text


# OpenAI (fallback)

def _openai_complete(prompt: str, system: Optional[str], max_tokens: int) -> str:
    import openai
    client = openai.OpenAI(api_key=os.environ['OPENAI_API_KEY'])
    messages = []
    if system:
        messages.append({'role': 'system', 'content': system})
    messages.append({'role': 'user', 'content': prompt})
    response = client.chat.completions.create(
        model=os.environ.get('LLM_MODEL', 'gpt-4o'),
        messages=messages,
        max_tokens=max_tokens,
    )
    return response.choices[0].message.content


def _openai_embed(text: str) -> list:
    import openai
    client = openai.OpenAI(api_key=os.environ['OPENAI_API_KEY'])
    response = client.embeddings.create(
        model='text-embedding-3-small',
        input=text[:8000],
    )
    return response.data[0].embedding
