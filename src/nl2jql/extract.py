"""Turn a question into slots, and report every word that went unused.

Extraction is deliberately rule-based and auditable. An LLM planner is welcome
upstream, but it must fill *these* slots: the failure mode this project targets
is a planner whose schema has no `reporter` field, so "from Jenny" quietly
evaporates and the user gets every ticket they own instead.

Order of extraction matters and is load-bearing. Time, project, label and
ordering phrases are claimed first, because they contain words a person pattern
would otherwise swallow: in "issues from Noah in the last 14 days", a greedy
name match turns `from Noah in` into the reporter.
"""

from __future__ import annotations

import re

from .people import resolve
from .slots import Role, Slots, Span, StatusClass

ISSUE_KEY = re.compile(r"\b([A-Z][A-Z0-9]{1,14}-\d+)\b")

# A person, as a human writes one. The capitalised and dotted-handle branches
# are wrapped in (?-i:...) because the module compiles with re.I for the
# surrounding English, and without the local override `[A-Z][a-z]+` would
# happily match `bugs dave` and hand back a two-word name that is half verb.
_NAME = r"""(?P<name>
      "[^"]{1,60}"
    | '[^']{1,60}'
    | [A-Za-z][\w.\-]*@[\w.\-]+
    | (?-i:[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)
    | (?-i:[a-z]+[._][a-z]+)
    | me | myself | my
)"""

# For `reporter: ivan` the field name already carries the intent, so a bare
# lowercase token is unambiguous and allowed.
_NAME_LOOSE = r"""(?P<name>
      "[^"]{1,60}"
    | '[^']{1,60}'
    | [\w.\-]+@[\w.\-]+
    | [\w.\-]+
)"""

_RE = re.X | re.I


def _rx(pattern: str) -> re.Pattern[str]:
    return re.compile(pattern, _RE)


# Order matters: the most specific phrasing wins, so "reported by" is tried
# before the bare "by", and "assigned to" before "assigned".
REPORTER_PATTERNS = [
    _rx(rf"\b(?:reported|raised|created|opened|filed|logged|submitted)\s+by\s+{_NAME}"),
    _rx(rf"\breporter\s*[:=]\s*{_NAME_LOOSE}"),
    _rx(rf"\bfrom\s+{_NAME}\b"),
    _rx(rf"\b{_NAME}\s+(?:reported|raised|created|open(?:ed)?|filed|logged|submitted)\b"),
]

# "assigned by X" is genuinely ambiguous: in Jira the person who performed the
# assignment lives in the changelog, not on the issue. We read it as reporter
# (what users nearly always mean) and say so.
AMBIGUOUS_BY_PATTERNS = [
    _rx(rf"\bassigned\s+by\s+{_NAME}"),
]

ASSIGNEE_PATTERNS = [
    _rx(rf"\bassigned\s+to\s+{_NAME}"),
    _rx(rf"\bassignee\s*[:=]\s*{_NAME_LOOSE}"),
    _rx(rf"\b{_NAME}'s\s+(?:tickets?|issues?|jiras?|bugs?|tasks?|plate)\b"),
    _rx(rf"\bowned\s+by\s+{_NAME}"),
]

# Asking who performed the assignment: not answerable in JQL.
AUTHOR_PATTERNS = [
    _rx(r"\bwho\s+(?:assigned|moved|transitioned|changed)\b"),
]

SELF_PATTERNS = [
    _rx(r"\b(?:to|on|for)\s+me\b"),
    _rx(r"\bon\s+my\s+plate\b"),
    _rx(r"\bmy|mine\b"),
    _rx(r"\bi\s+own\b"),
    _rx(r"\bam\s+i\b"),
]

# ANY is checked first so that "all my tickets including closed" is not read as
# a closed-only filter by the word "closed" it contains.
STATUS_PATTERNS: list[tuple[re.Pattern[str], StatusClass]] = [
    (_rx(r"\b(?:all|any|including\s+closed|regardless\s+of\s+status)\b"), StatusClass.ANY),
    (
        _rx(r"\b(?:in\s+progress|wip|being\s+worked\s+on|working\s+on(?:\s+right\s+now)?)\b"),
        StatusClass.IN_PROGRESS,
    ),
    (_rx(r"\b(?:closed|done|resolved|completed|finished|shipped)\b"), StatusClass.CLOSED),
    (_rx(r"\b(?:open|unresolved|outstanding|pending|still\s+to\s+do|not\s+done)\b"), StatusClass.OPEN),
]

TIME_PATTERNS: list[tuple[re.Pattern[str], int]] = [
    (_rx(r"\btoday\b"), 1),
    (_rx(r"\byesterday\b"), 2),
    (_rx(r"\b(?:this|past|last)\s+week\b"), 7),
    (_rx(r"\b(?:this|past|last)\s+fortnight\b"), 14),
    (_rx(r"\b(?:this|past|last)\s+month\b"), 30),
    (_rx(r"\b(?:this|past|last)\s+quarter\b"), 90),
]
RELATIVE_DAYS = _rx(r"\b(?:in\s+the\s+)?(?:last|past|previous)\s+(?P<n>\d{1,3})\s+days?\b")

PROJECT_PATTERNS = [
    _rx(r"\bproject\s*[:=]?\s*(?-i:(?P<proj>[A-Z][A-Z0-9]{1,14}))\b"),
    _rx(r"\b(?:in|for|under|on)\s+(?:the\s+)?(?-i:(?P<proj>[A-Z][A-Z0-9]{1,14}))\s+project\b"),
    _rx(r"\b(?:in|for|under)\s+(?-i:(?P<proj>[A-Z][A-Z0-9]{1,14}))\b"),
]
LABEL_PATTERNS = [
    _rx(r"\b(?:label(?:l?ed)?|tagged)\s*[:=]?\s*(?P<label>[\w\-]+)\b"),
]
ORDER_PATTERNS = [
    (_rx(r"\b(?:most\s+recent(?:ly)?|newest|latest|recently\s+updated)(?:\s+first)?\b"), "updated DESC"),
    (_rx(r"\b(?:oldest|least\s+recent|stalest)(?:\s+first)?\b"), "updated ASC"),
    (_rx(r"\bby\s+priority\b"), "priority DESC"),
]

TEXT_PATTERN = _rx(
    r"""\b(?:about|mentioning|containing|matching|regarding)\s+
        (?P<q>[\w\-\s]{2,60}?)
        (?=$|[,.?!]|\s+(?:from|by|reported|raised|created|assigned|owned)\b)"""
)

# Words that carry no query meaning, so their presence in the leftovers is not
# evidence that we dropped something.
_FILLER = frozenset(
    """
    a an the of and or to for in on at it its is are was were be been being
    do does did done show list find get give me my please can could would
    i you we they want need all any some there here that this these those
    jira jiras issue issues ticket tickets bug bugs task tasks story stories
    item items what which who whose where when how why
    s re ve ll t m am don doesn didn won isn aren
    assigned assign assignee reporter reported open closed status
    with without from by about only just still now right updated created
    including excluding regardless currently
    """.split()
)


def _consume(spans: list[Span], match: re.Match[str], slot: str) -> None:
    spans.append(Span(start=match.start(), end=match.end(), slot=slot))


def _overlaps(spans: list[Span], start: int, end: int) -> bool:
    return any(not (end <= s.start or start >= s.end) for s in spans)


def _leftovers(text: str, spans: list[Span]) -> list[str]:
    """Words of the question that no slot claimed, filler excluded."""
    out: list[str] = []
    for m in re.finditer(r"[A-Za-z][\w.\-@']*", text):
        if _overlaps(spans, m.start(), m.end()):
            continue
        word = m.group(0)
        if word.lower().strip("'") in _FILLER:
            continue
        out.append(word)
    return out


def extract(text: str, directory: list[str] | None = None) -> tuple[Slots, list[str]]:
    """Extract slots from `text`.

    Returns the slots and a list of human-readable notes about ambiguity the
    caller should surface rather than paper over.
    """
    slots = Slots()
    notes: list[str] = []
    spans = slots.spans

    def take_first(patterns, on_match) -> bool:
        for pattern in patterns:
            for m in pattern.finditer(text):
                if _overlaps(spans, m.start(), m.end()):
                    continue
                if on_match(m):
                    return True
        return False

    for m in ISSUE_KEY.finditer(text):
        slots.issue_keys.append(m.group(1))
        _consume(spans, m, "issue_key")

    # --- phrases that would otherwise be eaten by a name match -------------
    def _set_days(m: re.Match[str]) -> bool:
        slots.updated_within_days = int(m.group("n")) if "n" in m.groupdict() else None
        _consume(spans, m, "time")
        return True

    if not take_first([RELATIVE_DAYS], _set_days):
        for pattern, days in TIME_PATTERNS:
            m = pattern.search(text)
            if m and not _overlaps(spans, m.start(), m.end()):
                slots.updated_within_days = days
                _consume(spans, m, "time")
                break

    for pattern in PROJECT_PATTERNS:
        for m in pattern.finditer(text):
            if _overlaps(spans, m.start(), m.end()):
                continue
            proj = m.group("proj").upper()
            if proj not in slots.projects:
                slots.projects.append(proj)
            _consume(spans, m, "project")

    for pattern in LABEL_PATTERNS:
        for m in pattern.finditer(text):
            if _overlaps(spans, m.start(), m.end()):
                continue
            slots.labels.append(m.group("label"))
            _consume(spans, m, "label")

    for pattern, clause in ORDER_PATTERNS:
        m = pattern.search(text)
        if m and not _overlaps(spans, m.start(), m.end()):
            slots.order_by = clause
            _consume(spans, m, "order")
            break

    # --- who ---------------------------------------------------------------
    for pattern in AUTHOR_PATTERNS:
        m = pattern.search(text)
        if m and not _overlaps(spans, m.start(), m.end()):
            _consume(spans, m, "author")
            notes.append(
                "Who performed an assignment lives in the issue changelog, not in JQL. "
                "JQL can filter on reporter and assignee only."
            )
            break

    def person_setter(role: Role, slot: str):
        def _set(m: re.Match[str]) -> bool:
            raw = m.groupdict().get("name")
            if not raw:
                return False
            slots.people[role] = resolve(raw, directory)
            _consume(spans, m, slot)
            return True

        return _set

    take_first(ASSIGNEE_PATTERNS, person_setter(Role.ASSIGNEE, "assignee"))
    found_reporter = take_first(REPORTER_PATTERNS, person_setter(Role.REPORTER, "reporter"))
    if not found_reporter and take_first(AMBIGUOUS_BY_PATTERNS, person_setter(Role.REPORTER, "reporter")):
        notes.append(
            'Read "assigned by" as reporter (who raised the ticket). '
            "Jira stores who performed the assignment in the changelog, not on the issue."
        )

    if Role.ASSIGNEE not in slots.people:
        claimed = take_first(SELF_PATTERNS, lambda m: (_consume(spans, m, "assignee"), True)[1])
        if claimed:
            slots.people[Role.ASSIGNEE] = resolve("me", directory)
        elif Role.REPORTER in slots.people and _rx(r"\bassigned\b").search(text):
            # "list jiras assigned from Jenny": `assigned` with no target is me.
            slots.people[Role.ASSIGNEE] = resolve("me", directory)

    # --- status, after people, so "Heidi open" is a reporter not a filter --
    for pattern, status in STATUS_PATTERNS:
        m = pattern.search(text)
        if m and not _overlaps(spans, m.start(), m.end()):
            slots.status = status
            _consume(spans, m, "status")
            break

    m = TEXT_PATTERN.search(text)
    if m and not _overlaps(spans, m.start(), m.end()):
        slots.text_terms.extend(m.group("q").split())
        _consume(spans, m, "text")

    slots.unconsumed = _leftovers(text, spans)
    return slots, notes
