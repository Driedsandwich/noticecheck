"""The noticecheck command."""

import argparse
import json
from pathlib import Path
import sys

from . import check_notice


def main():
    parser = argparse.ArgumentParser(prog="noticecheck", description="Check application notices.")
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser(
        "check",
        help="create a checklist with exact quotes",
        description="Write a JSON checklist to standard output. The default check runs locally.",
    )
    check.add_argument("file", help="UTF-8 notice file, or - to read from standard input")
    check.add_argument(
        "--llm", action="store_true",
        help="send the full notice to Anthropic for Haiku to read (requires a signed-in Claude CLI)",
    )
    args = parser.parse_args()
    try:
        if args.file == "-":
            text = sys.stdin.read()
        else:
            # A model quote can span lines, so keep the file's exact line endings.
            with Path(args.file).open(encoding="utf-8", newline="" if args.llm else None) as source:
                text = source.read()
        result = check_notice(text, llm=args.llm)
    except (OSError, UnicodeError, RuntimeError) as error:
        parser.exit(1, f"noticecheck: {error}\n")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
