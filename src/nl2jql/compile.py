"""Slots to JQL, and a syntax check that needs no Jira.

Every clause emitted here traces back to a slot that extraction filled, so a
compiled query can always be explained field by field.
"""

from __future__ import annotations

from .people import CURRENT_USER
from .slots import Role, Slots, StatusClass

_STATUS_CLAUSE = {
    StatusClass.OPEN: "statusCategory != Done",
    StatusClass.CLOSED: "statusCategory = Done",
    StatusClass.IN_PROGRESS: 'statusCategory = "In Progress"',
    StatusClass.UNSPECIFIED: "",
    StatusClass.ANY: "",
}

_ROLE_FIELD = {Role.ASSIGNEE: "assignee", Role.REPORTER: "reporter"}


def quote(value: str) -> str:
    """Quote a JQL string literal, escaping the quote and backslash."""
    if value == CURRENT_USER:
        return value
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def to_jql(slots: Slots) -> str:
    """Compile slots into a JQL string. Returns "" for empty slots."""
    if slots.issue_keys:
        keys = ", ".join(quote(k) for k in slots.issue_keys)
        clause = f"key in ({keys})" if len(slots.issue_keys) > 1 else f"key = {slots.issue_keys[0]}"
        return clause

    clauses: list[str] = []

    if slots.projects:
        if len(slots.projects) == 1:
            clauses.append(f"project = {slots.projects[0]}")
        else:
            clauses.append("project in ({})".format(", ".join(slots.projects)))

    for role in (Role.ASSIGNEE, Role.REPORTER):
        person = slots.role(role)
        if person is None:
            continue
        field = _ROLE_FIELD[role]
        clauses.append(f"{field} = {quote(person.jql_value)}")

    status = _STATUS_CLAUSE[slots.status]
    if status:
        clauses.append(status)

    for label in slots.labels:
        clauses.append(f"labels = {quote(label)}")

    if slots.updated_within_days:
        clauses.append(f"updated >= -{slots.updated_within_days}d")
    if slots.created_within_days:
        clauses.append(f"created >= -{slots.created_within_days}d")

    if slots.text_terms:
        clauses.append(f"text ~ {quote(' '.join(slots.text_terms))}")

    jql = " AND ".join(clauses)
    if jql and slots.order_by:
        jql = f"{jql} ORDER BY {slots.order_by}"
    return jql


_OPERATORS = (
    "!=",
    ">=",
    "<=",
    "~",
    "=",
    ">",
    "<",
    " in ",
    " not in ",
    " is ",
    " was ",
    " changed",
)


def validate(jql: str) -> list[str]:
    """Cheap structural checks. Catches the mistakes a generator actually makes.

    This is not a JQL parser: it is a guard against shipping a query that Jira
    will reject, without paying a network round trip to find out.
    """
    problems: list[str] = []
    if not jql.strip():
        return ["query is empty"]

    if jql.count('"') % 2:
        problems.append("unbalanced double quote")
    if jql.count("(") != jql.count(")"):
        problems.append("unbalanced parenthesis")

    head = jql.split(" ORDER BY ", 1)[0]
    for clause in head.split(" AND "):
        clause = clause.strip()
        if not clause:
            problems.append("empty clause between AND keywords")
            continue
        if not any(op in clause for op in _OPERATORS):
            problems.append(f"clause has no operator: {clause!r}")

    if " ORDER BY " in jql:
        tail = jql.split(" ORDER BY ", 1)[1].strip()
        if not tail:
            problems.append("ORDER BY with no field")
        elif tail.split()[-1].upper() not in {"ASC", "DESC"} and len(tail.split()) > 1:
            problems.append(f"ORDER BY direction not recognised: {tail!r}")
    return problems
