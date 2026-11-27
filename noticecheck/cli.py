"""The noticecheck command."""

import argparse
import json
from pathlib import Path
import sys

from . import check_notice


def main():
    parser = argparse.ArgumentParser(prog="noticecheck")
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check", help="extract and verify a checklist")
    check.add_argument("file", help="UTF-8 notice file, or - for stdin")
    check.add_argument("--llm", action="store_true", help="send the notice via the Claude CLI using Haiku")
    args = parser.parse_args()
    try:
        text = sys.stdin.read() if args.file == "-" else Path(args.file).read_text(encoding="utf-8")
        result = check_notice(text, llm=args.llm)
    except (OSError, UnicodeError, RuntimeError) as error:
        parser.exit(1, f"noticecheck: {error}\n")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
