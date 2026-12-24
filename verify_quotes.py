"""返りの引用が、その案内の本文にそのままあるかを機械で照らす (空白の違いだけ許す・大文字小文字は区別)。
無い引用・空の引用の項目は「引用が無い」として落とす。他の案内の本文とは照らさない。
使い方: python3 -I verify_quotes.py --set dev --system llm   (llm_out_dev.json -> verified_llm_dev.json)
"""
import argparse, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import jload, jdump, contains_ws

SECTIONS = ("deadlines", "eligibility", "deliverables", "conflicts")

def verify_entry(entry, text, *, exact=False):
    """entry: 1 案内分の返り。戻り: (落とした後の entry, {section: [全項目数, 引用ありの数]})"""
    out = {"id": entry.get("id")}
    stat = {}
    for sec in SECTIONS:
        items = entry.get(sec)
        items = items if isinstance(items, list) else []
        if not exact:
            items = [item for item in items if isinstance(item, dict)]
        fields = ("quote_a", "quote_b") if sec == "conflicts" else ("quote",)
        keep = []
        found = {}  # quote -> True / False: the same line is looked up once
        near = 0    # items come in reading order, so look from the previous quote first
        for it in items:
            if not isinstance(it, dict):
                continue
            ok = True
            for field in fields:
                quote = it.get(field)
                if not exact or not isinstance(quote, str):
                    ok = quote_exists(text, quote, exact)
                else:
                    if quote not in found:
                        at = text.find(quote, near) if quote.strip() else -1
                        if at >= 0:
                            near = at
                        found[quote] = at >= 0 or quote_exists(text, quote, exact)
                    ok = found[quote]
                if not ok:
                    break
            if ok:
                keep.append(it)
        out[sec] = keep
        stat[sec] = [len(items), len(keep)]
    return out, stat

def quote_exists(text, quote, exact):
    if exact:
        return isinstance(quote, str) and bool(quote.strip()) and quote in text
    return contains_ws(text, str(quote or ""))

def verify_all(raw, notices):
    """raw: {id: entry}。返りに無い案内は空の抽出として残す (落とさない)。"""
    texts = {n["id"]: n["text"] for n in notices}
    ver, stats, missing = {}, {s: [0, 0] for s in SECTIONS}, 0
    for nid, text in texts.items():
        if nid not in raw:
            missing += 1
            ver[nid] = {"id": nid, **{s: [] for s in SECTIONS}}
            continue
        v, st = verify_entry(raw[nid], text)
        ver[nid] = v
        for s in SECTIONS:
            stats[s][0] += st[s][0]; stats[s][1] += st[s][1]
    return ver, stats, missing

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", required=True)
    ap.add_argument("--system", required=True, choices=["llm", "baseline"])
    a = ap.parse_args()
    raw = jload("%s_out_%s.json" % (a.system, a.set))
    ver, stats, missing = verify_all(raw, jload("notices_%s.json" % a.set))
    jdump("verified_%s_%s.json" % (a.system, a.set), ver)
    tot = sum(v[0] for v in stats.values()); ok = sum(v[1] for v in stats.values())
    print(a.set, a.system, "項目 %d 中 引用あり %d" % (tot, ok), stats, "返りに無い案内", missing)
