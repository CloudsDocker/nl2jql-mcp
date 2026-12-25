<!-- mcp-name: io.github.CloudsDocker/nl2jql -->

<div align="center">

<h1><code>nl2jql</code></h1>

**Compile English into JQL without losing the question.**

Zero dependencies · ships an MCP server · every dropped word reported, never guessed

<p>
  <a href="https://github.com/CloudsDocker/nl2jql-mcp/releases/latest"><img src="https://img.shields.io/github/v/release/CloudsDocker/nl2jql-mcp?color=0052CC&label=release" alt="Release"></a>
  <a href="https://github.com/CloudsDocker/nl2jql-mcp/actions/workflows/ci.yml"><img src="https://github.com/CloudsDocker/nl2jql-mcp/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="BENCHMARK.md"><img src="https://img.shields.io/badge/benchmark-46%20cases%20%C2%B7%2012%20categories-success" alt="Benchmark"></a>
  <img src="https://img.shields.io/badge/dependencies-0-brightgreen" alt="Zero dependencies">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-Apache--2.0-blue.svg" alt="License"></a>
  <img src="https://img.shields.io/badge/python-3.11%20%7C%203.12%20%7C%203.13-3776AB?logo=python&logoColor=white" alt="Python">
  <a href="https://modelcontextprotocol.io"><img src="https://img.shields.io/badge/MCP-server-8A2BE2" alt="MCP server">
  </a>
</p>

</div>

---

## The failure this exists to stop

A user asks their agent:

> list jiras assigned from Jenny

They mean *tickets Jenny raised that landed on me*. What they get back is **every ticket they
own** — thirteen rows, Jenny nowhere in them. No error. No warning. The table has data in it,
so it looks like the question was understood.

Here is why. The planner's schema had five fields — `action`, `key`, `query`, `profile`,
`include_closed` — and **none of them was `reporter`**. There was nowhere for *Jenny* to go, so
the fallback matched the word `assigned`, called `list_assigned`, and dropped the rest of the
sentence on the floor.

That is not a Jira bug or a model bug. It is a **slot bug**, and it is everywhere: a planner can
only preserve the parts of a question its schema has room for. `nl2jql` is the compiler that
has room for all of them — and that tells you, out loud, when a word did not fit.

```console
$ nl2jql "list jiras assigned from Jenny" -d "Jenny Wu" -d "Sam Patel"
assignee = currentUser() AND reporter = "Jenny Wu"
  Tickets assigned to you, reported by Jenny Wu.
  confidence 1.00
```

```console
$ nl2jql "my tickets blocked on the vendor"
assignee = currentUser()
  Tickets assigned to you.
  confidence 0.64
  ask: These words were not used in the query: 'blocked', 'vendor'. Say which field
       each should filter on, or confirm they are not filters.
```

The second query still runs. But the caller is told, in structured form, that two words of the
question went nowhere — so a UI can ask instead of quietly answering something else.

---

## 30 seconds

```bash
uvx --from git+https://github.com/CloudsDocker/nl2jql-mcp nl2jql \
  "open tickets in EDR reported by Umar updated this week, newest first"
```

```
project = EDR AND reporter = "Umar" AND statusCategory != Done AND updated >= -7d ORDER BY updated DESC
  Tickets in project EDR, reported by Umar, still open, updated in the last week, newest first.
  confidence 0.85
```

No Jira account, no API token, no network. The compiler never talks to Atlassian — it hands you
a query string, and you run it with whatever Jira client you already have.

Confidence caps at `0.85` here because no directory was supplied, so `Umar` could not be checked
against a real user. Pass `-d`, or set `NL2JQL_DIRECTORY`, and a verified name lifts it to `1.00`.
It never asks you to confirm a name it had no way to look up.

---

## The three fields everyone collapses

This table is the whole thesis.

| The user says | The field is | Why it gets confused |
| --- | --- | --- |
| "assigned **to** Bob", "Bob's tickets", "my jiras" | `assignee` | Who is holding it now |
| "**from** Jenny", "raised **by** Carol", "Dave filed" | `reporter` | Who created it — **not** an assignee |
| "**who** assigned this to me" | changelog author | Not a JQL field at all. Lives in `/issue/{key}/changelog` |

`nl2jql` keeps these three apart, and refuses the third honestly:

```python
>>> compile_jql("who assigned this ticket to me").notes
['Who performed an assignment lives in the issue changelog, not in JQL.
  JQL can filter on reporter and assignee only.']
```

`"assigned by Jenny"` is the genuinely ambiguous one. It is read as `reporter` — which is what
people almost always mean — and the assumption is returned in `notes` rather than hidden.

---

## Use it as an MCP server

`nl2jql` is not a Jira client and does not want to be one. It sits **in front of** the Jira MCP
server you already run — Atlassian's Rovo, or any community server — and hands it a query it can
trust.

```json
{
  "mcpServers": {
    "nl2jql": {
      "command": "uvx",
      "args": [
        "--from", "git+https://github.com/CloudsDocker/nl2jql-mcp#egg=nl2jql-mcp[mcp]",
        "nl2jql-mcp"
      ],
      "env": { "NL2JQL_DIRECTORY": "Jenny Wu,Sam Patel,Umar Khan" }
    }
  }
}
```

Tested against both `mcp` 1.x (`FastMCP`) and 2.x (`MCPServer`) in CI — the SDK renamed the
server class in 2.0, and this handles either.

| Tool | Does |
| --- | --- |
| `compile` | question → `{jql, explanation, slots, unconsumed, notes, clarify, confidence}` |
| `explain` | JQL → one English sentence, for a confirmation line in your UI |
| `resolve_person` | `Jenney` → `Jenny Wu`, with a confidence |
| `validate` | structural check on a JQL string, no Jira round trip |

`NL2JQL_DIRECTORY` is the list of names your Jira knows. Supplying it is what lets a misspelled
colleague resolve — and a misspelled colleague is the single commonest reason a *correct-looking*
JQL returns an empty table.

---

## Use it as a library

```bash
pip install git+https://github.com/CloudsDocker/nl2jql-mcp
```

```python
from nl2jql import compile_jql

result = compile_jql(
    "open tickets from Jenney last week",
    directory=["Jenny Wu", "Sam Patel"],
)

result.jql           # 'reporter = "Jenny Wu" AND statusCategory != Done AND updated >= -7d'
result.explanation   # 'Tickets reported by Jenny Wu, still open, updated in the last week.'
result.confidence    # 0.8  — a fuzzy name match costs confidence
result.slots.people  # {Role.REPORTER: Person(raw='Jenney', resolved='Jenny Wu', confidence=0.8)}
result.unconsumed    # []   — nothing in the question went unused
result.clarify       # []   — nothing to ask
result.ok            # True — safe to run unattended
```

The contract is `ok`. When it is `True`, every word of the question landed in a field and the
query is structurally valid. When it is `False`, `clarify` says what to ask.

---

## Why not just let the model write the JQL?

That is a real option, and sometimes the right one. Here is the honest trade:

| Approach | Preserves `reporter`? | Resolves `Jenney`? | Says what it dropped? | Cost per query |
| --- | --- | --- | --- | --- |
| Model emits JQL directly | Usually | No | No | 1 LLM call |
| Planner with a hand-written schema | **Only if the schema has the field** | No | No | 1 LLM call |
| Thin Jira MCP, JQL passed through | N/A — not its job | No | No | 0 |
| `nl2jql` | Yes, by construction | Yes, against your directory | Yes, in `unconsumed` | 0 |

Two things fall out of that last row. The compiler is **deterministic** — same question, same
query, every time, which is what makes a regression corpus possible at all. And it costs
**nothing**, so it is cheap to run as a cross-check on a query a model wrote: compile the
question yourself, compare, and escalate when the two disagree.

A model planner upstream is welcome. It just has to fill *these* slots.

---

## Benchmark

**46 cases across 12 categories**, all passing — see [`BENCHMARK.md`](BENCHMARK.md), regenerated
in CI from [`corpus/cases.jsonl`](corpus/cases.jsonl) so the table cannot drift from the code.

| Category | Covers |
| --- | --- |
| `role_separation` | 13 cases keeping reporter, assignee and "my tickets" apart |
| `fuzzy_name` | misspellings, emails, dotted handles |
| `dropped_intent` | words that map to no field — must raise a question, not an answer |
| `ambiguity` | phrasings JQL cannot answer, reported instead of guessed |
| `time` `status` `project` `label` `order` | the slots a greedy name match likes to swallow |
| `composite` | four or more slots in one sentence |
| `degenerate` | questions with no filter, which must not compile to "everything" |

Adding a case is one JSON line. If you have a question that compiles wrongly,
[open an issue](https://github.com/CloudsDocker/nl2jql-mcp/issues) with the sentence — that is
the single most useful contribution to this project.

---

## Four decisions that shaped it

**Extraction order is load-bearing.** Time, project, label and ordering phrases are claimed
*before* names. In "issues from Noah in the last 14 days", a name pattern that runs first
captures `Noah in` as the reporter. The compiler records a consumed span for every match, and
later patterns may not overlap one.

**Leftover words are a first-class output, not a log line.** `slots.unconsumed` is the only
mechanism that can catch a slot this compiler does not model yet. A query that silently answers
a narrower question is worse than one that admits it is unsure, because the user has no way to
tell the difference.

**Zero dependencies in the core.** Fuzzy matching is a capped Levenshtein in forty lines rather
than `rapidfuzz`; the MCP SDK is an optional extra. A compiler you drop into an existing agent
should not bring a dependency tree with it.

**Case sensitivity is the bug factory.** The pattern module compiles with `re.I` for the English
around a name, so the capitalised branches of the name pattern carry an explicit `(?-i:...)`.
Without it, `[A-Z][a-z]+` matches `bugs dave` and hands back a reporter that is half verb. That
one was found by the corpus, not by review.

---

## Install

```bash
pip install git+https://github.com/CloudsDocker/nl2jql-mcp            # library + CLI
pip install 'git+https://github.com/CloudsDocker/nl2jql-mcp#egg=nl2jql-mcp[mcp]'   # + MCP server
```

A PyPI release is not out yet, so there is deliberately no `pip install nl2jql-mcp` above — a
quickstart that does not run is worse than one extra line of URL. `release.yml` publishes on a
`v*` tag once trusted publishing is configured; this README changes in the same commit.

From source:

```bash
git clone https://github.com/CloudsDocker/nl2jql-mcp && cd nl2jql-mcp
uv sync --all-extras --dev && uv run pytest
```

## Contributing

A failing question is the best issue you can file. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[Apache-2.0](LICENSE)
