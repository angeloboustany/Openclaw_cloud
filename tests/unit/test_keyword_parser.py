"""Unit tests for the boolean keyword expression parser."""
import pytest
from lambdas.shared.keyword_parser import evaluate, parse_expression


def test_single_keyword_match():
    assert evaluate("iran", "US sanctions Iran oil") is True

def test_single_keyword_no_match():
    assert evaluate("china", "US sanctions Iran oil") is False

def test_and_both_match():
    assert evaluate("iran AND sanctions", "US sanctions Iran oil") is True

def test_and_one_missing():
    assert evaluate("iran AND china", "US sanctions Iran oil") is False

def test_or_first_matches():
    assert evaluate("iran OR russia", "US sanctions Iran oil") is True

def test_or_second_matches():
    assert evaluate("china OR iran", "US sanctions Iran oil") is True

def test_or_none_match():
    assert evaluate("china OR russia", "US sanctions Iran oil") is False

def test_not_excludes():
    assert evaluate("NOT china", "US sanctions Iran oil") is True

def test_not_present():
    assert evaluate("NOT iran", "US sanctions Iran oil") is False

def test_complex_expression():
    assert evaluate("(iran OR russia) AND sanctions", "US sanctions Iran oil") is True

def test_complex_expression_no_match():
    assert evaluate("(china OR russia) AND sanctions", "US sanctions Iran oil") is False

def test_empty_expression():
    assert evaluate("", "any text") is False

def test_case_insensitive():
    assert evaluate("IRAN", "us sanctions iran oil") is True

def test_nested_not():
    assert evaluate("sanctions AND NOT china", "US sanctions Iran oil") is True
