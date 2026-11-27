"""Build Python outputs for Node parity and optionally run the archived scorer."""

import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from baseline import extract
from common import jload
from verify_quotes import verify_all, verify_entry
from evaluate import evaluate, quote_rate


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--set", choices=["dev", "test"], required=True)
    parser.add_argument("--score", action="store_true", help="also run the original scorer with the gold file")
    args = parser.parse_args()
    notices = jload(f"notices_{args.set}.json")
    raw = {n["id"]: {"id": n["id"], **extract(n["text"])} for n in notices}

    expected = {}
    for notice in notices:
        notice_id = notice["id"]
        checked, stats = verify_entry(raw[notice_id], notice["text"], exact=True)
        checked.pop("id")
        expected[notice_id] = {**checked, "dropped": sum(total - kept for total, kept in stats.values())}

    result = {"notices": notices, "expected": expected}
    if args.score:
        verified, stats, missing = verify_all(raw, notices)
        metrics, failures = evaluate(jload(f"gold_{args.set}.json"), verified)
        metrics["quote_all"] = quote_rate(stats)
        metrics["missing_notices"] = [missing, len(notices)]
        result.update(metrics=metrics, failures=failures)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
