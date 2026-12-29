"""Text that goes into a prompt, and JSON that comes out of a reply."""

import time

import pytest

from wealth_book.llm import clean_user_text, json_objects


@pytest.mark.parametrize(
    ("reply", "objects"),
    [
        ('{"index": 0}', [{"index": 0}]),
        ('Here they are:\n```json\n[{"index": 0}, {"index": 1}]\n```', [{"index": 0}, {"index": 1}]),
        ('{"rows": [{"a": 1}]} and {"b": "}{"}', [{"rows": [{"a": 1}]}, {"b": "}{"}]),
        ('{"index": 0}, {"index": 1}', [{"index": 0}, {"index": 1}]),  # the brackets are lost
        ('[{"index": 0}, {"index": 1, "why": "a "quote""}, {"index": 2}]', [{"index": 0}, {"index": 2}]),
        ('{"rows": [{"a": 1}, {"a": 2}, {"a"', [{"a": 1}, {"a": 2}]),  # the reply ends early
        ("I cannot tell. [1, 2]", []),
    ],
    ids=["one", "fenced", "nested", "unbracketed", "one-broken", "unfinished", "none"],
)
def test_every_whole_object_of_a_reply_is_found(reply: str, objects: list[dict]) -> None:
    assert json_objects(reply) == objects


def test_user_text_is_one_line_of_80_characters_without_an_email_address() -> None:
    assert clean_user_text("Rent\nfor\x00May\u200b  from owner@example.com ") == "Rent for May from <EMAIL>"
    assert clean_user_text("x" * 100) == "x" * 80
    assert clean_user_text(12) == "12"


def test_an_email_address_that_crosses_the_80_character_cut_is_masked() -> None:
    assert clean_user_text("x" * 72 + " owner@example.com pays") == "x" * 72 + " <EMAIL>"
    assert clean_user_text("x" * 76 + " owner@example.com") == "x" * 76 + " <EM"


def test_a_long_word_of_at_signs_is_cleaned_at_once() -> None:
    started = time.monotonic()
    assert clean_user_text("a@" * 2000) == "a@" * 40
    assert time.monotonic() - started < 1
