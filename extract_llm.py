"""LLM (Claude Haiku だけ) で案内から確かめ表を抜く。4 本ずつ送る・総回数 20 回まで・cache.jsonl に残す。
使い方: python3 -I extract_llm.py --set dev [--batches 0-2]
  claude -p --model haiku --setting-sources "" --tools "" --no-session-persistence
  cwd は空のフォルダ (LLM_CWD)・stdin は閉じる (DEVNULL)・頼み文は引数で渡す。
呼び出しの記録は calls.jsonl (timeout・失敗も 1 回に数える)。cache の鍵は 頼み文+束の中身 の sha256。
"""
import argparse, json, os, re, subprocess, sys, time
from importlib.resources import files
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import P, jload, jdump, sha

import os
LLM_CWD = os.environ.get("NOTICECHECK_LLM_CWD", "/tmp/noticecheck_llm_cwd")
MAX_CALLS = 20
BATCH = 4
CMD = ["claude", "-p", "--model", "haiku", "--setting-sources", "", "--tools", "", "--no-session-persistence",
       "--output-format", "json"]

def read_jsonl(name):
    if not os.path.exists(P(name)):
        return []
    with open(P(name), encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]

def append_jsonl(name, obj):
    with open(P(name), "a", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False) + "\n")

def prompt_template():
    return files("noticecheck").joinpath("prompt.txt").read_text(encoding="utf-8")

def build_prompt(batch):
    tmpl = prompt_template().replace("{N}", str(len(batch)))
    body = "\n\n".join("=== NOTICE %s ===\n%s" % (n["id"], n["text"]) for n in batch)
    return tmpl + "\n\n" + body

def parse_reply(raw, ids):
    """壊れた = JSON が読めない・配列でない・要素に id が無い・id の集合が束と合わない。"""
    t = raw.strip()
    t = re.sub(r"^```(?:json)?\s*", "", t)
    t = re.sub(r"\s*```$", "", t)
    try:
        obj = json.loads(t)
    except Exception:
        a, b = t.find("["), t.rfind("]")
        if a < 0 or b < 0:
            return None, "json_unreadable"
        try:
            obj = json.loads(t[a:b + 1])
        except Exception:
            return None, "json_unreadable"
    if isinstance(obj, dict) and isinstance(obj.get("notices"), list):
        obj = obj["notices"]
    if not isinstance(obj, list) or not all(isinstance(x, dict) and isinstance(x.get("id"), str) for x in obj):
        return None, "bad_shape"
    got = [x["id"] for x in obj]
    if sorted(got) != sorted(ids) or len(set(got)) != len(got):
        return None, "id_mismatch"
    return obj, "ok"

def call_llm(prompt):
    n = len(read_jsonl("calls.jsonl"))
    if n >= MAX_CALLS:
        raise SystemExit("呼び出し回数が上限 %d に達したので止める" % MAX_CALLS)
    assert os.path.isdir(LLM_CWD) and not os.listdir(LLM_CWD), "LLM 用の cwd が空でない"
    t0 = time.time()
    status, out, err, rc = "ok", "", "", None
    try:
        r = subprocess.run(CMD + [prompt], stdin=subprocess.DEVNULL, capture_output=True, text=True,
                           cwd=LLM_CWD, timeout=420)
        out, err, rc = r.stdout, r.stderr[:500], r.returncode
        if rc != 0:
            status = "nonzero"
    except subprocess.TimeoutExpired:
        status = "timeout"
    append_jsonl("calls.jsonl", {"n": n + 1, "t": time.strftime("%Y-%m-%d %H:%M:%S"), "sec": round(time.time() - t0, 1),
                                 "status": status, "rc": rc})
    text, usage = "", None
    try:
        j = json.loads(out)
        text = j.get("result", "") if isinstance(j, dict) else out
        usage = list((j.get("modelUsage") or {}).keys()) if isinstance(j, dict) else None
    except Exception:
        text = out
    return text, usage, status, err

def run_set(sname, lo, hi):
    notices = jload("notices_%s.json" % sname)
    batches = [notices[i:i + BATCH] for i in range(0, len(notices), BATCH)]
    cache = {c["key"]: c for c in read_jsonl("cache.jsonl")}
    pv = sha(prompt_template())[:12]
    results = {}
    stats = {"batches": 0, "calls_made": 0, "retries": 0, "broken_final": 0}
    for bi, batch in enumerate(batches):
        if not (lo <= bi <= hi):
            continue
        ids = [n["id"] for n in batch]
        prompt = build_prompt(batch)
        key = sha(prompt)
        stats["batches"] += 1
        parsed = None
        for attempt in (1, 2):
            k = "%s#%d" % (key, attempt)
            if k not in cache:
                text, usage, status, err = call_llm(prompt)
                ent = {"key": k, "set": sname, "batch": bi, "attempt": attempt, "ids": ids, "prompt_ver": pv,
                       "call_status": status, "models": usage, "raw": text, "stderr": err}
                append_jsonl("cache.jsonl", ent)
                cache[k] = ent
                stats["calls_made"] += 1
                if attempt == 2:
                    stats["retries"] += 1
            ent = cache[k]
            parsed, why = parse_reply(ent["raw"], ids)
            ent["parse"] = why
            if parsed is not None:
                break
        if parsed is None:
            stats["broken_final"] += 1
            parsed = []
        for x in parsed:
            results[x["id"]] = x
    out_name = "llm_out_%s.json" % sname
    prev = jload(out_name) if os.path.exists(P(out_name)) else {}
    prev.update(results)
    jdump(out_name, prev)
    print(sname, stats, "累計の呼び出し回数(calls.jsonl)=", len(read_jsonl("calls.jsonl")))

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", required=True, choices=["dev", "test"])
    ap.add_argument("--batches", default="0-5")
    a = ap.parse_args()
    lo, hi = (int(x) for x in a.batches.split("-"))
    run_set(a.set, lo, hi)
