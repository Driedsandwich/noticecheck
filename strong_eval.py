"""強い比べの採点 (引用は落とさず数えるだけ)。strong_results.md / strong_results.csv を作る。"""
import json, os, sys, csv
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import P, jload, jdump, contains_ws
from extract_llm import parse_reply, BATCH
from verify_quotes import verify_all, SECTIONS
from evaluate import evaluate, quote_rate, pct, check_deadline
from common import canon_tz
import copy
from run_strong import read, build

notices = jload("notices_test.json"); gold = jload("gold_test.json")
batches = [notices[i:i + BATCH] for i in range(0, 24, BATCH)]
from common import sha
cache = {c["key"]: c for c in read("strong_cache.jsonl")}

def collect(model):
    raw, info = {}, {"batches_with_call": 0, "calls": 0, "retries": 0, "broken_final": 0, "secs": [], "models": set(), "statuses": []}
    for bi, batch in enumerate(batches):
        ids = [n["id"] for n in batch]; prompt = build(batch); parsed = None
        for attempt in (1, 2):
            c = cache.get("%s|%s#%d" % (model, sha(prompt), attempt))
            if not c: break
            if attempt == 1: info["batches_with_call"] += 1
            info["calls"] += 1; info["retries"] += attempt == 2
            info["secs"].append(c["sec"]); info["models"].update(c["models"] or []); info["statuses"].append(c["call_status"])
            parsed, _ = parse_reply(c["raw"], ids)
            if parsed is not None: break
        if parsed is None:
            info["broken_final"] += 1; parsed = []
        for x in parsed: raw[x["id"]] = x
    return raw, info

def to_ver(raw):
    """落とさずそのまま採点に渡す (返りに無い案内は空)。項目が dict でない物だけ除く。"""
    ver = {}
    for n in notices:
        e = raw.get(n["id"], {"id": n["id"]})
        v = {"id": n["id"]}
        for s in SECTIONS:
            items = e.get(s); v[s] = [x for x in items if isinstance(x, dict)] if isinstance(items, list) else []
        ver[n["id"]] = v
    return ver

rows = {}
for model in ("haiku", "sonnet", "opus"):
    raw, info = collect(model)
    if info["batches_with_call"] < 6:
        print("未完 (6 束そろっていない):", model, info["batches_with_call"]); continue
    _, stats, missing = verify_all(raw, notices)
    M, fails = evaluate(gold, to_ver(raw))
    M["quote_all"] = quote_rate(stats)
    for sec in SECTIONS: M["quote_" + sec] = (stats[sec][1], stats[sec][0])
    M["missing_notices"] = (missing, 24)
    jdump("strong_failures_%s.json" % model, fails)
    # 引用が本文に無い項目の一覧 (件数の根拠)
    bad = []
    texts = {n["id"]: n["text"] for n in notices}
    for nid, e in raw.items():
        if nid not in texts: continue
        for s in SECTIONS:
            for it in (e.get(s) or []):
                if not isinstance(it, dict): continue
                qs = [it.get("quote_a"), it.get("quote_b")] if s == "conflicts" else [it.get("quote")]
                if not all(contains_ws(texts[nid], str(q or "")) for q in qs):
                    bad.append({"id": nid, "section": s, "quotes": [str(q) for q in qs]})
    jdump("strong_badquotes_%s.json" % model, bad)
    tot_items = sum(v[0] for v in stats.values()); ok_items = sum(v[1] for v in stats.values())
    assert len(bad) == tot_items - ok_items, ("無い数の食い違い", len(bad), tot_items, ok_items)
    # 陽性の対照: 全引用の頭に本文に無い印を付けると、無い数が全項目数になる
    mut = copy.deepcopy(raw)
    for e in mut.values():
        for sec in SECTIONS:
            for it in (e.get(sec) or []):
                if isinstance(it, dict):
                    for qk in (("quote_a", "quote_b") if sec == "conflicts" else ("quote",)):
                        it[qk] = "@@@" + str(it.get(qk) or "")
    _, mst, _ = verify_all(mut, notices)
    mut_ok = sum(v[1] for v in mst.values()); mut_tot = sum(v[0] for v in mst.values())
    assert mut_ok == 0 and mut_tot == tot_items, ("陽性対照が落ちない", mut_ok, mut_tot, tot_items)
    M["nomatch_all"] = (tot_items - ok_items, tot_items)
    for sec in SECTIONS: M["nomatch_" + sec] = (stats[sec][0] - stats[sec][1], stats[sec][0])
    kinds = {"empty": 0, "ellipsis": 0, "other": 0}
    for b in bad:
        qs = b["quotes"]
        if any(q.strip() in ("", "None") for q in qs): kinds["empty"] += 1
        elif any(("..." in q or "…" in q) for q in qs): kinds["ellipsis"] += 1
        else: kinds["other"] += 1
    diag = {"対照: 引用の頭に印を付けた時の引用あり": "%d/%d (期待 0)" % (mut_ok, mut_tot), "無い項目の内訳": kinds}
    tz_unread = 0; nonlist = 0; ddl_conf = [0, 0]; ddl_clean = [0, 0]
    for g in gold:
        e = raw.get(g["id"])
        if e is None: continue
        if any(not isinstance(e.get(sec), list) for sec in SECTIONS): nonlist += 1
    for nid, e in raw.items():
        for it in (e.get("deadlines") or []):
            if isinstance(it, dict):
                tzv = it.get("timezone")
                if tzv not in (None, "", "null", "None") and canon_tz(tzv) is None: tz_unread += 1
    vv = to_ver(raw)
    for g in gold:
        d_ok, _, _ = check_deadline(g, vv[g["id"]])
        tgt = ddl_conf if g["conflict"] else ddl_clean
        tgt[0] += d_ok; tgt[1] += 1
    diag.update({"時間帯が空でないのに読めなかった締切の項目数": tz_unread, "欄が配列でなかった案内の数": nonlist,
                 "締切が正: 罠あり": "%d/%d" % tuple(ddl_conf), "締切が正: 罠なし": "%d/%d" % tuple(ddl_clean)})
    info["diag"] = diag
    rows[model] = (M, info)

# 前の便の C (Haiku・今の仕組み・test) は results.csv から読む
C = {}
for r in csv.DictReader(open(P("results.csv"), encoding="utf-8")):
    if r["set"] == "test" and r["system"] == "llm":
        C[r["metric"]] = (int(r["value"]), int(r["denominator"]) if r["denominator"] != "" else None)
calls = read("calls.jsonl"); csecs = [c["sec"] for c in calls[9:15]]
cache_c = [c for c in read("cache.jsonl") if c["set"] == "test"]

names = [("deadline", "締切 (日付+時間帯)"), ("elig", "資格 (4 つ全部)"), ("deliv", "出す物 (全項目)"), ("all3", "3 欄ぜんぶ正"),
         ("quote_all", "引用が本文にそのままある (落とす前の全項目)"), ("nomatch_all", "引用が本文にそのまま無い項目 (数と全項目)"), ("conflict_kept", "食い違いを残した (罠あり 10)"),
         ("false_conflict_notices", "誤検出 (罠なし 14 本のうち)"), ("confusion_notices", "関係の無い日付を締切に入れた案内 (24 本のうち)"),
         ("confusion_entries", "  その項目数"), ("deliv_extra_entries", "正解に無い出す物の項目数"), ("missing_notices", "返りに無かった案内")]
cols = [("C: haiku + 今の仕組み", C, sum(csecs) / 24.0, ["claude-haiku-5-5"])]
for m, (M, info) in rows.items():
    cols.append(("強い比べ: " + m, M, sum(info["secs"]) / 24.0, sorted(info["models"])))
L = ["# 強い比べの結果 (test 24 本・自動生成 strong_eval.py)", "",
     "強い比べは頼み文 strong_prompt.txt (引用をそのまま写せとは頼まない)。引用は落とさず数えるだけ。C の列は前の便の results.csv (test / llm)。", "",
     "| 指標 | " + " | ".join(c[0] for c in cols) + " |", "|---|" + "---|" * len(cols)]
def cell(M, k):
    v = M.get(k)
    if v is None: return "-"
    return str(v[0]) if v[1] is None else pct(*v)
for k, lab in names:
    L.append("| %s | %s |" % (lab, " | ".join(cell(c[1], k) for c in cols)))
for sec in SECTIONS:
    L.append("| 引用が無い: %s | %s |" % (sec, " | ".join(cell(c[1], "nomatch_" + sec) for c in cols)))
L.append("| 1 本あたりの秒 (呼び出しの秒の合計 / 24) | " + " | ".join("%.1f" % c[2] for c in cols) + " |")
L.append("| 実際のモデル名 (modelUsage) | " + " | ".join(",".join(c[3]) for c in cols) + " |")
for sec in SECTIONS:
    L.append("| 引用あり: %s | %s |" % (sec, " | ".join(cell(c[1], "quote_" + sec) for c in cols)))
L.append("")
for m, (M, info) in rows.items():
    L.append("- %s: 呼んだ回数 %d (送り直し %d・最終的に壊れた束 %d)・状態 %s" % (m, info["calls"], info["retries"], info["broken_final"], sorted(set(info["statuses"]))))
for m, (M, info) in rows.items():
    L.append("- %s の診断: %s" % (m, json.dumps(info["diag"], ensure_ascii=False)))
open(P("strong_results.md"), "w", encoding="utf-8").write("\n".join(L) + "\n")
with open(P("strong_results.csv"), "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f); w.writerow(["system", "metric", "value", "denominator"])
    for lab, M, sec, mm in cols:
        for k, v in M.items():
            if isinstance(v, tuple): w.writerow([lab, k, v[0], "" if v[1] is None else v[1]])
        w.writerow([lab, "sec_per_notice", round(sec, 2), ""])
print("\n".join(L))
