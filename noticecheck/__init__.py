"""Quote-verified checklist extraction for one notice."""

from baseline import extract
from verify_quotes import verify_entry


def check_notice(text: str, *, llm: bool = False) -> dict:
    if llm:
        from .claude import read_notice
        raw = read_notice(text)
    else:
        raw = extract(text)
    verified, counts = verify_entry(raw, text, exact=True)
    verified.pop("id")
    verified["dropped"] = sum(total - kept for total, kept in counts.values())
    return verified
