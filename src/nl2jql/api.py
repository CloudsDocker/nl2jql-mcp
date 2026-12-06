"""The public surface: compile a question, and refuse to guess quietly.

    >>> compile_jql("list jiras assigned from Jenny").jql
    'assignee = currentUser() AND reporter = "Jenny"'

A caller that ignores `clarify` still gets a defensible query. A caller that
honours it never runs a query the user did not ask for.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .compile import to_jql, validate
from .explain import explain
from .extract import extract
from .slots import Role, Slots


@dataclass
class CompileResult:
    jql: str
    slots: Slots
    confidence: float
    explanation: str
    notes: list[str] = field(default_factory=list)
    clarify: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        """Safe to run without asking the user anything first."""
        return bool(self.jql) and not self.problems and not self.clarify

    def to_dict(self) -> dict:
        return {
            "jql": self.jql,
            "confidence": round(self.confidence, 3),
            "explanation": self.explanation,
            "slots": {
                "assignee": _person_dict(self.slots, Role.ASSIGNEE),
                "reporter": _person_dict(self.slots, Role.REPORTER),
                "status": self.slots.status.value,
                "projects": self.slots.projects,
                "issue_keys": self.slots.issue_keys,
                "labels": self.slots.labels,
                "updated_within_days": self.slots.updated_within_days,
                "text_terms": self.slots.text_terms,
                "order_by": self.slots.order_by,
            },
            "unconsumed": self.slots.unconsumed,
            "notes": self.notes,
            "clarify": self.clarify,
            "problems": self.problems,
            "ok": self.ok,
        }


def _person_dict(slots: Slots, role: Role) -> dict | None:
    person = slots.role(role)
    if person is None:
        return None
    return {
        "raw": person.raw,
        "resolved": person.resolved,
        "confidence": round(person.confidence, 3),
    }


# A dropped word is the symptom this project exists to catch, so it costs the
# most confidence. An unresolved name costs less: the query still runs, it just
# may return nothing.
_PENALTY_PER_UNCONSUMED = 0.18
_MIN_PERSON_CONFIDENCE = 0.8
_CLARIFY_BELOW = 0.75


def compile_jql(
    text: str,
    directory: list[str] | None = None,
    *,
    default_project: str | None = None,
) -> CompileResult:
    """Compile a natural-language question into JQL.

    `directory` is the list of names Jira knows — account ids, emails or
    display names. Supplying it is what lets `Jenney` reach `Jenny` and what
    lifts confidence out of the clarify band.
    """
    slots, notes = extract(text, directory)
    if default_project and not slots.projects and not slots.issue_keys:
        slots.projects.append(default_project.upper())

    confidence = 1.0
    clarify: list[str] = []

    if slots.unconsumed:
        confidence -= _PENALTY_PER_UNCONSUMED * len(slots.unconsumed)
        clarify.append(
            "These words were not used in the query: "
            + ", ".join(repr(w) for w in slots.unconsumed)
            + ". Say which field each should filter on, or confirm they are not filters."
        )

    for role in (Role.ASSIGNEE, Role.REPORTER):
        person = slots.role(role)
        if person is None:
            continue
        confidence = min(confidence, person.confidence)
        # Only question a name when a directory was supplied, because only then
        # is "that name is not one of ours" a thing we actually know.
        if directory and person.confidence < _MIN_PERSON_CONFIDENCE:
            if person.resolved and person.resolved.lower() != person.raw.lower():
                clarify.append(f"Did you mean {person.resolved!r} by {role.value} {person.raw!r}?")
            else:
                clarify.append(
                    f"Could not confirm {role.value} {person.raw!r} against the user directory."
                )

    if slots.is_empty:
        confidence = 0.0
        clarify.append("No filter could be read from the question.")

    jql = to_jql(slots)
    problems = validate(jql) if jql else ["no clause could be built from the question"]

    # Clarifications below the band are advisory; the query still stands.
    if confidence >= _CLARIFY_BELOW:
        clarify = []

    return CompileResult(
        jql=jql,
        slots=slots,
        confidence=max(0.0, min(1.0, confidence)),
        explanation=explain(jql),
        notes=notes,
        clarify=clarify,
        problems=problems,
    )
