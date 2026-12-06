"""JQL back to English, so a UI can show what it is about to run.

Echoing the query back in words is what turns a silent wrong answer into a
caught one: "Showing tickets reported by Jenny and assigned to you" is
something a user can disagree with.
"""

from __future__ import annotations

import re

from .people import CURRENT_USER

_CLAUSE = re.compile(
    r"""^\s*(?P<field>[A-Za-z]+)\s*
        (?P<op>!=|>=|<=|~|=|>|<|\s+in\s+|\s+not\s+in\s+)\s*
        (?P<value>.+?)\s*$""",
    re.X,
)

_PHRASE = {
    ("assignee", "="): "assigned to {v}",
    ("assignee", "!="): "not assigned to {v}",
    ("reporter", "="): "reported by {v}",
    ("reporter", "!="): "not reported by {v}",
    ("project", "="): "in project {v}",
    ("labels", "="): "labelled {v}",
    ("text", "~"): "mentioning {v}",
    ("summary", "~"): "whose summary mentions {v}",
    ("key", "="): "ticket {v}",
    ("priority", "="): "at priority {v}",
}


def _value(raw: str) -> str:
    raw = raw.strip()
    if raw == CURRENT_USER:
        return "you"
    if raw.startswith(("(", "[")):
        return raw.strip("()[]").replace(",", " or ")
    return raw.strip('"').strip("'")


def _relative_days(raw: str) -> str | None:
    m = re.fullmatch(r"-(\d+)d", raw.strip())
    if not m:
        return None
    days = int(m.group(1))
    if days == 1:
        return "today"
    if days == 7:
        return "in the last week"
    if days == 30:
        return "in the last month"
    return f"in the last {days} days"


def explain(jql: str) -> str:
    """Render `jql` as one English sentence."""
    if not jql.strip():
        return "An empty query, which would return nothing."

    body, _, order = jql.partition(" ORDER BY ")
    parts: list[str] = []
    for clause in body.split(" AND "):
        m = _CLAUSE.match(clause)
        if not m:
            parts.append(clause.strip())
            continue
        field, op, raw = m.group("field"), m.group("op").strip(), m.group("value")
        value = _value(raw)

        if field in {"updated", "created"}:
            window = _relative_days(raw) or raw
            parts.append(f"{field} {window}")
            continue
        if field == "statusCategory":
            done = value.lower() in {"done"}
            if op == "!=":
                parts.append("still open" if done else f"not {value}")
            else:
                parts.append("closed" if done else value.lower())
            continue

        template = _PHRASE.get((field, op))
        parts.append(template.format(v=value) if template else f"{field} {op} {value}")

    sentence = "Tickets " + ", ".join(parts) if parts else "All tickets"
    if order:
        direction = "newest first" if "DESC" in order.upper() else "oldest first"
        sentence += f", {direction}"
    return sentence + "."
