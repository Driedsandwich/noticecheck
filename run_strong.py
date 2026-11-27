"""強い比べ: 普通の頼みで同じ案内 (test 24 本) を読ませる。モデルごとに 6 回 (4 本ずつ)。strong_cache.jsonl に残す。
使い方: python3 -I run_strong.py --model haiku|sonnet|opus
"""
import argparse, json, os, sys, time, subprocess
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import P, jload, sha
from extract_llm import parse_reply, LLM_CWD, BATCH

def append(name, obj):
    with open(P(name), "a", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False) + "\n")

def read(name):
    if not os.path.exists(P(name)):
        return []
    with open(P(name), encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]

def build(batch):
    tmpl = open(P("strong_prompt.txt"), encoding="utf-8").read().replace("{N}", str(len(batch)))
    body = "\n\n".join("=== NOTICE %s ===\n%s" % (n["id"], n["text"]) for n in batch)
    return tmpl.rstrip("\n") + "\n\n" + body

def call(model, prompt):
    assert os.path.isdir(LLM_CWD) and not os.listdir(LLM_CWD), "LLM 用の cwd が空でない"
    cmd = ["claude", "-p", "--model", model, "--setting-sources", "", "--tools", "", "--no-session-persistence",
           "--output-format", "json", prompt]
    t0 = time.time(); status = "ok"; out = ""; rc = None; err = ""
    try:
        r = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, cwd=LLM_CWD, timeout=900)
        out, rc, err = r.stdout, r.returncode, r.stderr[:500]
        if rc != 0: status = "nonzero"
    except subprocess.TimeoutExpired:
        status = "timeout"
    sec = round(time.time() - t0, 1)
    text, models, usage = "", None, None
    try:
        j = json.loads(out); text = j.get("result", ""); usage = j.get("modelUsage") or {}; models = list(usage.keys())
    except Exception:
        text = out
    return text, models, usage, status, sec, rc, err

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--model", required=True)
    a = ap.parse_args()
    notices = jload("notices_test.json")
    assert len(notices) == 24 and all(n["id"] in {"n%02d" % i for i in range(25, 49)} for n in notices)
    batches = [notices[i:i + BATCH] for i in range(0, 24, BATCH)]
    cache = {c["key"]: c for c in read("strong_cache.jsonl")}
    for bi, batch in enumerate(batches):
        ids = [n["id"] for n in batch]; prompt = build(batch)
        for attempt in (1, 2):
            k = "%s|%s#%d" % (a.model, sha(prompt), attempt)
            if k not in cache:
                text, models, usage, status, sec, rc, err = call(a.model, prompt)
                ent = {"key": k, "model_arg": a.model, "batch": bi, "attempt": attempt, "ids": ids, "models": models, "modelUsage": usage,
                       "call_status": status, "sec": sec, "rc": rc, "raw": text, "stderr": err, "t": time.strftime("%Y-%m-%d %H:%M:%S")}
                append("strong_cache.jsonl", ent); cache[k] = ent
                append("strong_calls.jsonl", {"model_arg": a.model, "batch": bi, "attempt": attempt, "sec": sec, "status": status, "rc": rc, "models": models})
                if status != "ok":
                    print("STOP: 呼び出しが ok でない", a.model, bi, attempt, status, rc, err, flush=True); sys.exit(2)
            obj, why = parse_reply(cache[k]["raw"], ids)
            print(a.model, bi, attempt, why, cache[k]["sec"], cache[k]["models"], flush=True)
            if obj is not None:
                break
