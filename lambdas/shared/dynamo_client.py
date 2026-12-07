import boto3
import os
from typing import Any, Optional


def _get_resource():
    return boto3.resource('dynamodb')


def get_table(table_name: str):
    return _get_resource().Table(table_name)


def put_item(table_name: str, item: dict) -> dict:
    table = get_table(table_name)
    return table.put_item(Item=item)


def get_item(table_name: str, key: dict) -> Optional[dict]:
    table = get_table(table_name)
    response = table.get_item(Key=key)
    return response.get('Item')


def update_item(table_name: str, key: dict, update_expr: str, expr_values: dict, expr_names: dict = None) -> dict:
    table = get_table(table_name)
    kwargs = {'Key': key, 'UpdateExpression': update_expr, 'ExpressionAttributeValues': expr_values}
    if expr_names:
        kwargs['ExpressionAttributeNames'] = expr_names
    return table.update_item(**kwargs)


def query_items(table_name: str, key_condition: str, expr_values: dict, index_name: str = None) -> list:
    table = get_table(table_name)
    kwargs = {'KeyConditionExpression': key_condition, 'ExpressionAttributeValues': expr_values}
    if index_name:
        kwargs['IndexName'] = index_name
    response = table.query(**kwargs)
    return response.get('Items', [])


def delete_item(table_name: str, key: dict) -> dict:
    table = get_table(table_name)
    return table.delete_item(Key=key)
