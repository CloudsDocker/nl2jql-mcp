"""Resolve a name as typed to a name Jira knows, with no dependencies.

`Jenney` must reach `Jenny`, and `jenny.wu@corp.com` must reach the same person
as `Jenny Wu`. A misspelled colleague is the single most common reason a
correct-looking JQL returns zero rows.
"""

from __future__ import annotations

from .slots import Person

_SELF_WORDS = frozenset(
    {
        "me",
        "my",
        "mine",
        "myself",
        "i",
        "currentuser",
        "current user",
        "我",
        "我的",
    }
)

CURRENT_USER = "currentUser()"


def _edit_distance(a: str, b: str, cap: int = 3) -> int:
    """Levenshtein distance, abandoned once it exceeds `cap`."""
    if a == b:
        return 0
    if abs(len(a) - len(b)) > cap:
        return cap + 1
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, start=1):
        cur = [i] + [0] * len(b)
        for j, cb in enumerate(b, start=1):
            cur[j] = min(
                prev[j] + 1,
                cur[j - 1] + 1,
                prev[j - 1] + (ca != cb),
            )
        if min(cur) > cap:
            return cap + 1
        prev = cur
    return prev[-1]


def _candidate_keys(entry: str) -> list[str]:
    """The strings a directory entry can be matched against."""
    low = entry.lower()
    keys = {low}
    if "@" in low:
        local = low.split("@", 1)[0]
        keys.add(local)
        keys.add(local.replace(".", " ").replace("_", " "))
    parts = [p for p in low.replace(".", " ").replace("_", " ").split() if p]
    keys.update(parts)
    if parts:
        keys.add(" ".join(parts))
    return [k for k in keys if k]


def _normalise_raw(raw: str) -> list[str]:
    """Forms of a user-typed name worth trying against the directory.

    `jenny.wu@corp.com` has to reach the directory entry `Jenny Wu`, so the
    domain goes and the separators become spaces.
    """
    low = raw.lower()
    forms = [low]
    if "@" in low:
        local = low.split("@", 1)[0]
        forms.append(local)
        forms.append(local.replace(".", " ").replace("_", " "))
    if "." in low or "_" in low:
        forms.append(low.replace(".", " ").replace("_", " "))
    seen: set[str] = set()
    return [f for f in forms if f and not (f in seen or seen.add(f))]


def is_self_reference(raw: str) -> bool:
    return raw.strip().lower().rstrip("'s") in _SELF_WORDS


def resolve(raw: str, directory: list[str] | None = None) -> Person:
    """Map `raw` onto a directory entry.

    Returns a `Person` whose `confidence` is 1.0 for an exact or self match and
    is scaled down by the edit distance of a fuzzy match.

    With no directory the confidence is 0.85: unverified, but not suspect. The
    caller gave us no way to check the name, so asking them to confirm it would
    be a question they cannot answer either.
    """
    raw = raw.strip().strip("\"'")
    if is_self_reference(raw):
        return Person(raw=raw, resolved=CURRENT_USER, confidence=1.0)
    if not directory:
        return Person(raw=raw, resolved=None, confidence=0.85)

    forms = _normalise_raw(raw)
    for entry in directory:
        keys = _candidate_keys(entry)
        if any(form in keys for form in forms):
            return Person(raw=raw, resolved=entry, confidence=1.0)

    best: tuple[int, str] | None = None
    for entry in directory:
        for key in _candidate_keys(entry):
            for form in forms:
                dist = _edit_distance(form, key)
                if dist <= 2 and (best is None or dist < best[0]):
                    best = (dist, entry)
    if best is not None:
        dist, entry = best
        return Person(raw=raw, resolved=entry, confidence=1.0 - 0.2 * dist)
    return Person(raw=raw, resolved=None, confidence=0.3)
