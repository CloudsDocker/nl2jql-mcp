# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.1] - 2026-12-25

### Added
- `Slots.is_self(role)`: true when a role resolved to the asking user, so a caller
  mapping onto a "my issues" endpoint can tell "assigned to me" from "assigned to Bob".
- `StatusClass.UNSPECIFIED`, the new default: "no status mentioned" is now distinct from
  an explicit `ANY`. Both still emit no JQL clause. `Slots.is_empty` treats UNSPECIFIED as empty.
- MCP registry manifest (`server.json`).

## [0.1.0] - 2026-12-06

First release.

### Added
- `compile_jql()` — a natural-language question to JQL, with the slots that were
  filled, the words that were not used, a confidence, and clarifying questions.
- Separate `assignee`, `reporter` and changelog-author handling. A question about
  who performed an assignment is refused with an explanation rather than answered
  with an assignee filter.
- `resolve()` — name resolution against a user directory, tolerating
  misspellings, emails and dotted handles, on a dependency-free capped
  Levenshtein.
- `explain()` — JQL rendered as one English sentence, for a confirmation line.
- `validate()` — structural JQL checks with no Jira round trip.
- MCP server exposing `compile`, `explain`, `resolve_person` and `validate`.
  Works on both `mcp` 1.x (`FastMCP`) and 2.x (`MCPServer`).
- `nl2jql` CLI.
- A 46-case conformance corpus across 12 categories, and `BENCHMARK.md`
  regenerated from it in CI.

[0.1.1]: https://github.com/CloudsDocker/nl2jql-mcp/releases/tag/v0.1.1
[0.1.0]: https://github.com/CloudsDocker/nl2jql-mcp/releases/tag/v0.1.0
