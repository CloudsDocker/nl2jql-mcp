# Contributing

## The most useful contribution

**A question that compiles wrongly.** Open an issue with the sentence, what you
expected, and what you got:

```
question: escalated jiras from Tariq needing signoff
expected: reporter = "Tariq" AND labels = "escalated"
actual:   reporter = "Tariq"
```

Every rule in this project came from a sentence that broke it. One line in
`corpus/cases.jsonl` is worth more than a paragraph of design discussion.

## Setup

```bash
git clone https://github.com/CloudsDocker/nl2jql-mcp && cd nl2jql-mcp
uv sync --all-extras --dev
uv run pytest
uv run ruff check .
```

## Adding a case

Append one JSON object per line to `corpus/cases.jsonl`:

```json
{"id": "role-014", "category": "role_separation", "text": "bugs Sam logged against me", "jql": "assignee = currentUser() AND reporter = \"Sam\""}
```

Use `expect_clarify` or `expect_notes` in place of `jql` when the right behaviour
is to ask rather than to answer. Optional keys: `directory` (names to resolve
against) and `note` (why the case matters).

Then regenerate the table — CI checks it is current:

```bash
uv run python tools/build_benchmark.py
```

## House rules

- **The core stays dependency-free.** The MCP SDK is an optional extra; nothing
  else may enter `dependencies`.
- **No slot may be filled silently.** If a pattern claims part of the question,
  it records a span. If a word is claimed by nothing, it has to appear in
  `unconsumed`.
- **New patterns need a case first.** Add the failing corpus line, watch it fail,
  then make it pass.
- **`reporter`, `assignee` and changelog author never merge.** A change that
  routes one to another will be declined, however convenient the phrasing.
