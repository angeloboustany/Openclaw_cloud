"""JSON Schema / OpenAPI validation helper."""
import json
from typing import Tuple


def validate_schema(schema: dict) -> Tuple[bool, str]:
    """
    Validate that a dict is a well-formed JSON Schema or OpenAPI schema.
    Returns (is_valid, error_message).
    """
    if not isinstance(schema, dict):
        return False, 'Schema must be a JSON object'

    # Check for OpenAPI format
    if 'openapi' in schema or 'swagger' in schema:
        return _validate_openapi(schema)

    # Check for JSON Schema format
    return _validate_json_schema(schema)


def _validate_json_schema(schema: dict) -> Tuple[bool, str]:
    """Validate a JSON Schema document."""
    try:
        import jsonschema
        jsonschema.Draft7Validator.check_schema(schema)
        return True, ''
    except ImportError:
        # jsonschema not installed; do basic structural check
        return _basic_schema_check(schema)
    except Exception as e:
        return False, str(e)


def _validate_openapi(schema: dict) -> Tuple[bool, str]:
    """Basic OpenAPI schema validation."""
    version = schema.get('openapi', schema.get('swagger', ''))
    if not version:
        return False, 'Missing openapi/swagger version field'
    if 'info' not in schema:
        return False, 'Missing required field: info'
    if 'paths' not in schema and 'components' not in schema:
        return False, 'OpenAPI schema must have paths or components'
    return True, ''


def _basic_schema_check(schema: dict) -> Tuple[bool, str]:
    """Basic structural check when jsonschema library is not available."""
    valid_types = {'object', 'array', 'string', 'number', 'integer', 'boolean', 'null'}

    if 'type' in schema:
        schema_type = schema['type']
        if isinstance(schema_type, str) and schema_type not in valid_types:
            return False, f'Invalid type: {schema_type}'
        if isinstance(schema_type, list):
            for t in schema_type:
                if t not in valid_types:
                    return False, f'Invalid type in array: {t}'

    # Recursively check properties
    if 'properties' in schema:
        if not isinstance(schema['properties'], dict):
            return False, 'properties must be an object'
        for prop_name, prop_schema in schema['properties'].items():
            if not isinstance(prop_schema, dict):
                return False, f'Property {prop_name} schema must be an object'

    return True, ''
