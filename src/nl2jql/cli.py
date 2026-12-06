"""`nl2jql "<question>"` — compile from a shell, no Jira needed."""

from __future__ import annotations

import argparse
import json
import sys

from .api import compile_jql


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="nl2jql",
        description="Compile a natural-language Jira question into JQL.",
    )
    parser.add_argument("question", nargs="+", help="the question, in quotes")
    parser.add_argument(
        "-d",
        "--directory",
        action="append",
        default=[],
        metavar="NAME",
        help="a name Jira knows; repeat to build the directory",
    )
    parser.add_argument("-p", "--project", help="default project key when the question names none")
    parser.add_argument("--json", action="store_true", help="emit the full result as JSON")
    args = parser.parse_args(argv)

    result = compile_jql(
        " ".join(args.question),
        directory=args.directory or None,
        default_project=args.project,
    )

    if args.json:
        json.dump(result.to_dict(), sys.stdout, indent=2)
        sys.stdout.write("\n")
        return 0 if result.ok else 1

    print(result.jql or "(no query)")
    print(f"  {result.explanation}")
    print(f"  confidence {result.confidence:.2f}")
    for note in result.notes:
        print(f"  note: {note}")
    for question in result.clarify:
        print(f"  ask: {question}")
    for problem in result.problems:
        print(f"  problem: {problem}", file=sys.stderr)
    return 0 if result.ok else 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
