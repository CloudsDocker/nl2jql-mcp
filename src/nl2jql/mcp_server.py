"""MCP server: a JQL compiler any Jira MCP can sit behind.

Four tools, no Jira credentials, no network. Point your agent at this to turn a
question into JQL, then hand that JQL to whichever Jira server you already run
(Atlassian's Rovo, or any of the community ones).

Run it:

    uvx --from 'git+https://github.com/CloudsDocker/nl2jql-mcp#egg=nl2jql-mcp[mcp]' nl2jql-mcp

Or in a client config:

    {"mcpServers": {"nl2jql": {"command": "uvx", "args": ["--from",
      "git+https://github.com/CloudsDocker/nl2jql-mcp#egg=nl2jql-mcp[mcp]",
      "nl2jql-mcp"]}}}
"""

from __future__ import annotations

import os

from .api import compile_jql as _compile
from .compile import validate as _validate
from .explain import explain as _explain
from .people import resolve as _resolve

INSTRUCTIONS = """\
Compile a natural-language Jira question into JQL without losing any part of the
question. Call `compile` first, then run the returned `jql` with your Jira
server's own search tool.

Honour the response fields:
  - `clarify` is non-empty: ask the user those questions before running the JQL.
  - `notes` is non-empty: tell the user what was assumed.
  - `unconsumed` lists words of the question no filter used.

`reporter`, `assignee` and changelog author are three different things. Never
answer a question about one by filtering on another.
"""


def _directory_from_env() -> list[str] | None:
    raw = os.environ.get("NL2JQL_DIRECTORY", "").strip()
    if not raw:
        return None
    return [name.strip() for name in raw.split(",") if name.strip()]


def _server_class():
    """The SDK's decorator-style server, across the 1.x/2.x rename.

    `mcp` 2.x renamed `FastMCP` to `MCPServer`; the constructor and the `tool`
    decorator kept the same shape, so one wiring covers both.
    """
    try:
        from mcp.server.mcpserver import MCPServer

        return MCPServer
    except ModuleNotFoundError:
        from mcp.server.fastmcp import FastMCP

        return FastMCP


def build_server():  # pragma: no cover - thin wiring over the MCP SDK
    server = _server_class()(name="nl2jql", instructions=INSTRUCTIONS)
    env_directory = _directory_from_env()

    @server.tool(
        description=(
            "Compile a natural-language Jira question into JQL. Returns the query, a "
            "plain-English explanation, the slots that were filled, any words that went "
            "unused, and clarifying questions to ask when confidence is low."
        )
    )
    def compile(
        text: str,
        directory: list[str] | None = None,
        default_project: str | None = None,
    ) -> dict:
        result = _compile(
            text,
            directory=directory or env_directory,
            default_project=default_project,
        )
        return result.to_dict()

    @server.tool(
        description=(
            "Render an existing JQL query as one English sentence, so a user can confirm "
            "or correct it before it runs."
        )
    )
    def explain(jql: str) -> dict:
        return {"jql": jql, "explanation": _explain(jql)}

    @server.tool(
        description=(
            "Resolve a name as typed onto a name Jira knows, tolerating misspellings, "
            "emails and dotted handles. Returns the match and a confidence."
        )
    )
    def resolve_person(name: str, directory: list[str] | None = None) -> dict:
        person = _resolve(name, directory or env_directory)
        return {
            "raw": person.raw,
            "resolved": person.resolved,
            "confidence": round(person.confidence, 3),
        }

    @server.tool(
        description=(
            "Check a JQL query for structural errors without calling Jira. Returns an "
            "empty problem list when the query is well formed."
        )
    )
    def validate(jql: str) -> dict:
        problems = _validate(jql)
        return {"jql": jql, "ok": not problems, "problems": problems}

    return server


def main() -> None:  # pragma: no cover - process entry point
    build_server().run()


if __name__ == "__main__":  # pragma: no cover
    main()
