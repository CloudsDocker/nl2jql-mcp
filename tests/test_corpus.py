"""Run every case in corpus/cases.jsonl. This file is the project's contract."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from nl2jql import compile_jql

CORPUS = Path(__file__).resolve().parents[1] / "corpus" / "cases.jsonl"


def load_cases() -> list[dict]:
    with CORPUS.open(encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


CASES = load_cases()


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_case(case: dict) -> None:
    result = compile_jql(case["text"], directory=case.get("directory"))

    if "jql" in case:
        assert result.jql == case["jql"], (
            f"\n  question : {case['text']!r}"
            f"\n  expected : {case['jql']}"
            f"\n  actual   : {result.jql}"
        )
        assert not result.problems, result.problems

    if case.get("expect_clarify"):
        assert result.clarify, f"{case['id']} should have asked for clarification"
    if case.get("expect_notes"):
        assert result.notes, f"{case['id']} should have emitted a note"


def test_no_case_silently_drops_a_named_person() -> None:
    """A capitalised name in the question must land in a role slot or in clarify."""
    for case in CASES:
        result = compile_jql(case["text"], directory=case.get("directory"))
        roles_filled = bool(result.slots.people)
        named = any(w[:1].isupper() for w in result.slots.unconsumed)
        if named and not roles_filled:
            assert result.clarify, f"{case['id']} dropped a name with no clarification"
