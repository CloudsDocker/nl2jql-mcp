from __future__ import annotations

import pytest

from nl2jql import Role, compile_jql, explain, resolve, to_jql, validate
from nl2jql.extract import extract
from nl2jql.slots import Slots, StatusClass


class TestRoleSeparation:
    """The reason this library exists."""

    def test_from_person_is_reporter_not_assignee(self) -> None:
        result = compile_jql("list jiras assigned from Jenny")
        assert result.slots.role(Role.REPORTER).raw == "Jenny"
        assert result.slots.role(Role.ASSIGNEE).resolved == "currentUser()"
        assert result.jql == 'assignee = currentUser() AND reporter = "Jenny"'

    def test_reporter_is_never_written_to_the_assignee_field(self) -> None:
        for text in ("issues raised by Carol", "tickets from Dave", "bugs Erin filed"):
            slots, _ = extract(text)
            assert Role.REPORTER in slots.people, text
            assert Role.ASSIGNEE not in slots.people, text

    def test_changelog_question_is_refused_not_rerouted(self) -> None:
        result = compile_jql("who assigned this ticket to me")
        assert result.notes
        assert "changelog" in result.notes[0].lower()

    def test_assigned_by_is_flagged(self) -> None:
        result = compile_jql("jiras assigned by Jenny")
        assert result.slots.role(Role.REPORTER).raw == "Jenny"
        assert any("changelog" in n.lower() for n in result.notes)


class TestNothingIsDroppedSilently:
    def test_unmapped_words_are_reported(self) -> None:
        result = compile_jql("my tickets blocked on the vendor")
        assert "blocked" in result.slots.unconsumed
        assert result.clarify
        assert result.confidence < 0.75

    def test_a_clean_question_has_no_leftovers(self) -> None:
        result = compile_jql("my open tickets reported by Alice")
        assert result.slots.unconsumed == []
        assert result.ok

    def test_empty_question_does_not_compile_to_match_everything(self) -> None:
        result = compile_jql("hello")
        assert result.jql == ""
        assert not result.ok
        assert result.clarify


class TestPeople:
    def test_misspelling_resolves(self) -> None:
        person = resolve("Jenney", ["Jenny Wu", "Sam Patel"])
        assert person.resolved == "Jenny Wu"
        assert person.confidence < 1.0

    def test_email_resolves_to_display_name(self) -> None:
        assert resolve("jenny.wu@corp.com", ["Jenny Wu"]).resolved == "Jenny Wu"

    def test_dotted_handle_resolves(self) -> None:
        assert resolve("sam.patel", ["Sam Patel"]).resolved == "Sam Patel"

    @pytest.mark.parametrize("word", ["me", "my", "myself", "I"])
    def test_self_reference(self, word: str) -> None:
        assert resolve(word).resolved == "currentUser()"

    def test_unknown_name_is_low_confidence(self) -> None:
        assert resolve("Zebediah", ["Jenny Wu"]).confidence < 0.5

    def test_no_directory_is_not_full_confidence(self) -> None:
        assert resolve("Jenny").confidence < 1.0


class TestCompile:
    def test_quotes_are_escaped(self) -> None:
        slots = Slots()
        slots.labels.append('needs "review"')
        assert '\\"review\\"' in to_jql(slots)

    def test_current_user_is_not_quoted(self) -> None:
        assert 'assignee = currentUser()' in compile_jql("my jiras").jql

    def test_multiple_keys_use_in(self) -> None:
        assert compile_jql("compare DIT-1 and DIT-2").jql == 'key in ("DIT-1", "DIT-2")'

    def test_status_any_emits_no_clause(self) -> None:
        slots = Slots(status=StatusClass.ANY)
        slots.projects.append("SN")
        assert to_jql(slots) == "project = SN"

    def test_default_project_applied_only_when_absent(self) -> None:
        assert compile_jql("my jiras", default_project="sn").jql.startswith("project = SN")
        assert compile_jql("my jiras in EDR", default_project="SN").jql.startswith("project = EDR")


class TestValidate:
    @pytest.mark.parametrize(
        "jql",
        [
            'assignee = currentUser() AND reporter = "Jenny"',
            "key = SN-1",
            "project = SN AND updated >= -7d ORDER BY updated DESC",
        ],
    )
    def test_accepts_good_queries(self, jql: str) -> None:
        assert validate(jql) == []

    @pytest.mark.parametrize(
        "jql",
        [
            "",
            'reporter = "Jenny',
            "project in (SN, EDR",
            "assignee currentUser()",
            'reporter = "Jenny" AND  AND project = SN',
        ],
    )
    def test_rejects_bad_queries(self, jql: str) -> None:
        assert validate(jql)


class TestExplain:
    def test_round_trip_reads_as_english(self) -> None:
        sentence = explain('assignee = currentUser() AND reporter = "Jenny"')
        assert "assigned to you" in sentence
        assert "reported by Jenny" in sentence

    def test_relative_window(self) -> None:
        assert "last week" in explain("updated >= -7d")

    def test_open_status(self) -> None:
        assert "still open" in explain("statusCategory != Done")

    def test_empty_query_is_called_out(self) -> None:
        assert "empty" in explain("").lower()

    def test_every_compiled_query_explains(self) -> None:
        for text in ("my open jiras", "issues from Carol last week", "show SN-1"):
            result = compile_jql(text)
            assert result.explanation.endswith(".")
            assert result.explanation != "An empty query, which would return nothing."


class TestUnspecifiedVersusAny:
    """"Not mentioned" and "explicitly all" both emit no clause but are not the same."""

    def test_no_status_word_is_unspecified(self) -> None:
        assert compile_jql("my jiras").slots.status is StatusClass.UNSPECIFIED

    def test_all_including_closed_is_an_explicit_any(self) -> None:
        assert compile_jql("all my tickets including closed").slots.status is StatusClass.ANY

    def test_both_emit_no_status_clause(self) -> None:
        for text in ("my jiras", "all my tickets including closed"):
            assert "statusCategory" not in compile_jql(text).jql


class TestIsSelf:
    """A caller routing onto a "my issues" endpoint must be able to tell these apart."""

    def test_my_jiras_is_self(self) -> None:
        assert compile_jql("my jiras").slots.is_self(Role.ASSIGNEE)

    def test_a_named_assignee_is_not_self(self) -> None:
        slots = compile_jql("tickets assigned to Bob").slots
        assert slots.role(Role.ASSIGNEE) is not None
        assert not slots.is_self(Role.ASSIGNEE)

    def test_absent_role_is_not_self(self) -> None:
        assert not compile_jql("issues raised by Carol").slots.is_self(Role.ASSIGNEE)

    def test_a_name_that_resolves_is_still_not_self(self) -> None:
        slots = compile_jql("tickets assigned to Jenney", directory=["Jenny Wu"]).slots
        assert not slots.is_self(Role.ASSIGNEE)
