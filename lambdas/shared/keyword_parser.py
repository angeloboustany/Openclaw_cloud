"""
Boolean keyword expression parser for subscription matching.
Supports AND, OR, NOT operators with parentheses grouping.
"""
import re
from typing import Callable


def parse_expression(expr: str) -> Callable[[str], bool]:
    """
    Parse a boolean keyword expression and return a callable evaluator.
    
    Supported syntax:
      - Simple keyword: "iran"
      - AND: "iran AND sanctions"
      - OR: "iran OR russia"
      - NOT: "NOT china"
      - Grouping: "(iran OR russia) AND sanctions"
    
    Returns a function that takes a text string and returns True if it matches.
    """
    expr = expr.strip()
    if not expr:
        return lambda text: False

    tokens = _tokenize(expr)
    ast = _parse_tokens(tokens)
    return _build_evaluator(ast)


def _tokenize(expr: str):
    """Tokenize the expression into keywords and operators."""
    token_pattern = re.compile(
        r'\bAND\b|\bOR\b|\bNOT\b|[()]|"[^"]*"|\'[^\']*\'|\S+',
        re.IGNORECASE
    )
    tokens = token_pattern.findall(expr)
    return [t.strip('"\'') for t in tokens]


def _parse_tokens(tokens: list):
    """Parse tokens into an AST using recursive descent."""
    pos = [0]

    def peek():
        if pos[0] < len(tokens):
            return tokens[pos[0]].upper()
        return None

    def consume():
        t = tokens[pos[0]]
        pos[0] += 1
        return t

    def parse_or():
        left = parse_and()
        while peek() == 'OR':
            consume()
            right = parse_and()
            left = ('OR', left, right)
        return left

    def parse_and():
        left = parse_not()
        while peek() == 'AND':
            consume()
            right = parse_not()
            left = ('AND', left, right)
        return left

    def parse_not():
        if peek() == 'NOT':
            consume()
            operand = parse_primary()
            return ('NOT', operand)
        return parse_primary()

    def parse_primary():
        t = peek()
        if t == '(':
            consume()
            node = parse_or()
            if peek() == ')':
                consume()
            return node
        else:
            return ('KEYWORD', consume())

    return parse_or()


def _build_evaluator(ast) -> Callable[[str], bool]:
    """Build a callable evaluator from the AST."""
    if ast[0] == 'KEYWORD':
        keyword = ast[1].lower()
        return lambda text: keyword in text.lower()
    elif ast[0] == 'AND':
        left = _build_evaluator(ast[1])
        right = _build_evaluator(ast[2])
        return lambda text: left(text) and right(text)
    elif ast[0] == 'OR':
        left = _build_evaluator(ast[1])
        right = _build_evaluator(ast[2])
        return lambda text: left(text) or right(text)
    elif ast[0] == 'NOT':
        operand = _build_evaluator(ast[1])
        return lambda text: not operand(text)
    else:
        return lambda text: False


def evaluate(expr: str, text: str) -> bool:
    """Convenience function: evaluate an expression against text."""
    evaluator = parse_expression(expr)
    return evaluator(text)
