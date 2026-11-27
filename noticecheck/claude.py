"""Explicitly opt-in extraction via the Claude CLI."""

import json
import subprocess
from tempfile import TemporaryDirectory

from extract_llm import CMD, build_prompt, parse_reply
from verify_quotes import SECTIONS


def read_notice(text):
    notice_id = "notice"
    prompt = build_prompt([{"id": notice_id, "text": text}])
    try:
        with TemporaryDirectory(prefix="noticecheck-") as cwd:
            reply = subprocess.run(
                CMD + [prompt], stdin=subprocess.DEVNULL, capture_output=True,
                text=True, encoding="utf-8", cwd=cwd, timeout=420,
            )
    except FileNotFoundError as error:
        raise RuntimeError("Install and authenticate the Claude CLI to use --llm.") from error
    except subprocess.TimeoutExpired as error:
        raise RuntimeError("The Claude CLI timed out.") from error
    if reply.returncode:
        raise RuntimeError("The Claude CLI failed. Check its authentication and model access.")
    try:
        envelope = json.loads(reply.stdout)
    except json.JSONDecodeError:
        envelope = None
    raw = envelope.get("result") if isinstance(envelope, dict) else reply.stdout
    items, status = parse_reply(raw, [notice_id]) if isinstance(raw, str) else (None, "bad_shape")
    if not items or not all(isinstance(items[0].get(section), list) for section in SECTIONS):
        raise RuntimeError(f"The Claude CLI returned an invalid checklist ({status}).")
    return items[0]
