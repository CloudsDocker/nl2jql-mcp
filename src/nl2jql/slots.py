"""The slot model: what a Jira question can actually ask for.

The whole point of this module is that `assignee`, `reporter` and `author` are
three separate fields. Collapsing them is the bug this project exists to stop.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

CURRENT_USER = "currentUser()"


class Role(StrEnum):
    """Who a person named in the question is, relative to the ticket.

    ASSIGNEE  - currently responsible for the ticket (Jira `assignee`)
    REPORTER  - created/raised the ticket (Jira `reporter`)
    AUTHOR    - performed a field change; only answerable via the changelog,
                not via JQL. Kept distinct so we can refuse honestly instead
                of silently answering a different question.
    """

    ASSIGNEE = "assignee"
    REPORTER = "reporter"
    AUTHOR = "author"


@dataclass(frozen=True)
class Person:
    """A person reference, as written by the user and as resolved."""

    raw: str
    resolved: str | None = None
    confidence: float = 1.0

    @property
    def jql_value(self) -> str:
        return self.resolved or self.raw


class StatusClass(StrEnum):
    """A status filter, where "not mentioned" and "explicitly all" differ.

    Both emit no JQL clause, but a caller mapping onto an endpoint with its own
    default - Jira's "my open issues", say - needs to tell them apart. Treating
    UNSPECIFIED as ANY silently widens "my tickets" to include closed ones.
    """

    UNSPECIFIED = "unspecified"
    OPEN = "open"
    CLOSED = "closed"
    IN_PROGRESS = "in_progress"
    ANY = "any"


@dataclass
class Span:
    """A consumed region of the input, so we can prove nothing was dropped."""

    start: int
    end: int
    slot: str


@dataclass
class Slots:
    """Everything extracted from one question, plus what was *not* used."""

    people: dict[Role, Person] = field(default_factory=dict)
    status: StatusClass = StatusClass.UNSPECIFIED
    projects: list[str] = field(default_factory=list)
    issue_keys: list[str] = field(default_factory=list)
    labels: list[str] = field(default_factory=list)
    updated_within_days: int | None = None
    created_within_days: int | None = None
    text_terms: list[str] = field(default_factory=list)
    order_by: str | None = None
    spans: list[Span] = field(default_factory=list)
    unconsumed: list[str] = field(default_factory=list)

    def role(self, role: Role) -> Person | None:
        return self.people.get(role)

    def is_self(self, role: Role) -> bool:
        """True when this role resolved to the asking user rather than a named person.

        Callers routing onto a "my issues" endpoint must check this: an endpoint that
        means *assigned to me* will answer a question about Bob with the caller's own
        tickets, which looks like a result and is not one.
        """
        person = self.people.get(role)
        return person is not None and person.resolved == CURRENT_USER

    @property
    def is_empty(self) -> bool:
        return not (
            self.people
            or self.projects
            or self.issue_keys
            or self.labels
            or self.text_terms
            or self.updated_within_days
            or self.created_within_days
            or self.status is not StatusClass.UNSPECIFIED
        )
