"""Catalog search must treat what the user types literally: `%`, `_` and `!` are not wildcards."""
from decimal import Decimal

import pytest


@pytest.fixture
def shop(make_session):
    s = make_session()
    for title, author in [
        ("100% Cotton", "Weaver"),
        ("1000 Ways", "Counter"),
        ("Dune", "Herbert"),
        ("snake_case Guide", "Python"),
        ("Hello! World", "Greeter"),
        (r"C:\temp", "Dos"),
    ]:
        s.admin.add_book(title, author, Decimal("10.00"), 5)
    return s


def found(shop, query):
    books, _warning = shop.catalog.search(query)
    return sorted(b.title for b in books)


def test_percent_is_matched_literally(shop):
    assert found(shop, "100%") == ["100% Cotton"]  # not "1000 Ways" as well


def test_lone_percent_does_not_return_every_book(shop):
    assert found(shop, "%") == ["100% Cotton"]


def test_underscore_is_matched_literally(shop):
    assert found(shop, "_") == ["snake_case Guide"]
    assert found(shop, "snake_case") == ["snake_case Guide"]
    assert found(shop, "snakeXcase") == []  # `_` must not match any single character


def test_escape_character_is_matched_literally(shop):
    assert found(shop, "!") == ["Hello! World"]
    assert found(shop, "Hello!") == ["Hello! World"]


def test_backslash_is_matched_literally(shop):
    assert found(shop, "\\") == [r"C:\temp"]
    assert found(shop, r"C:\t") == [r"C:\temp"]


def test_search_by_title_and_by_author_still_works(shop):
    assert found(shop, "dun") == ["Dune"]
    assert found(shop, "HERBERT") == ["Dune"]  # case-insensitive, as before
    assert found(shop, "ways") == ["1000 Ways"]
    assert found(shop, "weav") == ["100% Cotton"]
    assert found(shop, "nothing like this") == []
