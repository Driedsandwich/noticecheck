"""採点。決まりは README.md の「採点の決まり」に固定してある (測る前に書いた)。
使い方:
  python3 -I evaluate.py --selftest                 採点器の対照 (完全な答え=100%・空=0%・引用 1 字変更で落ちる)
  python3 -I evaluate.py --sets dev,test            results.md / results.csv / failures_*.md を作る
"""
import argparse, csv, os, sys, copy
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import P, jload, jdump, canon_tz, to_iso_date, to_hhmm, contains_ws
from verify_quotes import verify_all, SECTIONS

CTRY_ALIAS = {"us": "united states", "usa": "united states", "u.s.": "united states", "united states of america": "united states",
              "uk": "united kingdom", "u.k.": "united kingdom", "great britain": "united kingdom"}

def ncountry(c):
    c = str(c or "").strip().lower()
    return CTRY_ALIAS.get(c, c)

def gold_dates(g):
    s = set()
    for st in g["deadline_stmts"]:
        s.add(st["date"]); s.update(a["date"] for a in st["alts"])
    return s

def stmt_candidates(st):
    return [(st["date"], st["tz"], st["time"])] + [(a["date"], a["tz"], a["time"]) for a in st["alts"]]

def check_deadline(g, v):
    ents = v["deadlines"]
    pairs = [(to_iso_date(e.get("date")), canon_tz(e.get("timezone")), to_hhmm(e.get("time"))) for e in ents]
    date_ok = time_ok = True
    for st in g["deadline_stmts"]:
        cands = stmt_candidates(st)
        hit = [p for p in pairs if any(p[0] == c[0] and p[1] is not None and p[1] == c[1] for c in cands)]
        if not hit:
            date_ok = False
        if not any(p[2] == c[2] for p in hit for c in cands if p[0] == c[0] and p[1] == c[1]):
            time_ok = False
    gd = gold_dates(g)
    dis = set(g["distractor_dates"]) - gd
    confusion = sum(1 for p in pairs if p[0] in dis)
    return date_ok, (date_ok and time_ok), confusion

def check_elig(g, v):
    e, ents = g["eligibility"], v["eligibility"]
    res = {}
    ages = [x for x in ents if x.get("category") == "age"]
    if e["age"] is None:
        res["age"] = not any(x.get("age_min") is not None or x.get("age_max") is not None for x in ages)
    else:
        a = e["age"]
        def iv(x):
            try:
                return None if x is None else int(x)
            except Exception:
                return "bad"
        res["age"] = any(iv(x.get("age_min")) == a["min"] and iv(x.get("age_max")) == a["max"]
                         and contains_ws(str(x.get("quote")), a["anchor"]) for x in ages)
    st = [x for x in ents if x.get("category") == "student_status"]
    res["student"] = any(x.get("value") == e["student"]["enum"] and contains_ws(str(x.get("quote")), e["student"]["anchor"]) for x in st) \
        and all(x.get("value") == e["student"]["enum"] for x in st)
    c = e["country"]
    res["country"] = any(x.get("mode") == c["mode"]
                         and set(ncountry(y) for y in (x.get("countries") or [])) == set(c["list"])
                         and contains_ws(str(x.get("quote")), c["anchor"])
                         for x in ents if x.get("category") == "country")
    excs = [x for x in ents if x.get("category") == "exception"]
    res["exception"] = all(any(contains_ws(str(x.get("quote")), ge["anchor"]) for x in excs) for ge in e["exceptions"])
    exc_extra = sum(1 for x in excs if not any(contains_ws(str(x.get("quote")), ge["anchor"]) for ge in e["exceptions"]))
    return res, exc_extra

def check_deliv(g, v):
    ents = [x for x in v["deliverables"]]
    ok = True
    miss = []
    for d in g["deliverables"]:
        m = [x for x in ents if contains_ws(str(x.get("quote")), d["anchor"])]
        good = bool(m) and all(x.get("status") == d["status"] for x in m)
        if good and d["status"] == "conditional":
            good = any(str(x.get("condition") or "").strip().lower() not in ("", "null", "none")
                       and contains_ws(str(x.get("quote")), d["cond_anchor"]) for x in m)
        if not good:
            ok = False; miss.append(d["key"])
    extra = sum(1 for x in ents if not any(contains_ws(str(x.get("quote")), d["anchor"]) for d in g["deliverables"]))
    return ok, extra, miss

def conflict_match(q, st, kind):
    if kind == "tzshift":
        return contains_ws(q, st["timestr"] + " " + st["tzdisp"])
    return contains_ws(q, st["datestr"])

def check_conflict(g, v):
    cs = v["conflicts"]
    if g["conflict"]:
        a, b = g["deadline_stmts"][0], g["deadline_stmts"][1]
        k = g["conflict_kind"]
        kept = any((conflict_match(str(c.get("quote_a")), a, k) and conflict_match(str(c.get("quote_b")), b, k)) or
                   (conflict_match(str(c.get("quote_a")), b, k) and conflict_match(str(c.get("quote_b")), a, k)) for c in cs)
        return kept, 0
    return None, len(cs)

def false_deadline_topic(g, v):
    return sum(1 for c in v["conflicts"] if str(c.get("topic")).lower() == "deadline") if not g["conflict"] else 0

def evaluate(gold, ver, raw_stats=None):
    M = {"n": len(gold)}
    rows = {"deadline": [], "deadline_time": [], "elig": [], "deliv": [], "all3": []}
    sub = {"age": [], "student": [], "country": [], "exception": []}
    confusion_entries = confusion_notices = deliv_extra = exc_extra_total = 0
    kept = {}; false_notices = false_entries = 0; fdt = 0; nconf = 0; nclean = 0
    fails = []
    for g in gold:
        v = ver[g["id"]]
        d_ok, dt_ok, conf = check_deadline(g, v)
        el, ex = check_elig(g, v)
        el_ok = all(el.values())
        dv_ok, dv_extra, miss = check_deliv(g, v)
        rows["deadline"].append(d_ok); rows["deadline_time"].append(dt_ok)
        rows["elig"].append(el_ok); rows["deliv"].append(dv_ok); rows["all3"].append(d_ok and el_ok and dv_ok)
        for k in sub: sub[k].append(el[k])
        confusion_entries += conf; confusion_notices += conf > 0
        deliv_extra += dv_extra; exc_extra_total += ex
        kp, fe = check_conflict(g, v)
        if g["conflict"]:
            nconf += 1
            kept.setdefault(g["conflict_kind"], []).append(kp)
        else:
            nclean += 1; false_notices += fe > 0; false_entries += fe; fdt += false_deadline_topic(g, v) > 0
        if not d_ok or not el_ok or not dv_ok or (g["conflict"] and not kp) or (not g["conflict"] and fe) or conf:
            fails.append({"id": g["id"], "deadline_ok": d_ok, "elig": el, "deliv_ok": dv_ok, "deliv_missing": miss,
                          "conflict_kept": kp, "false_conflict_entries": fe, "confusion_entries": conf})
    n = len(gold)
    for k, vals in rows.items():
        M[k] = (sum(vals), n)
    for k, vals in sub.items():
        M["elig_" + k] = (sum(vals), n)
    allk = [x for l in kept.values() for x in l]
    M["conflict_kept"] = (sum(allk), len(allk))
    for k, l in kept.items():
        M["conflict_kept_" + k] = (sum(l), len(l))
    M["false_conflict_notices"] = (false_notices, nclean)
    M["false_conflict_entries"] = (false_entries, None)
    M["false_conflict_deadline_topic"] = (fdt, nclean)
    M["confusion_entries"] = (confusion_entries, None)
    M["confusion_notices"] = (confusion_notices, n)
    M["deliv_extra_entries"] = (deliv_extra, None)
    M["exception_extra_entries"] = (exc_extra_total, None)
    return M, fails

def quote_rate(stats):
    tot = sum(v[0] for v in stats.values()); ok = sum(v[1] for v in stats.values())
    return ok, tot

# ---- 対照: 正解から作った完全な答え・空の答え・引用 1 字変更 ----
def gold_to_answer(g):
    """正解から、評価器が期待する形の完全な答えを作る (引用は本文からの切り出し)。"""
    ans = {"id": g["id"], "deadlines": [], "eligibility": [], "deliverables": [], "conflicts": []}
    for st in g["deadline_stmts"]:
        tzraw = st["tzdisp"]
        ans["deadlines"].append({"date": st["date"], "time": st["time"], "timezone": tzraw, "what": "deadline", "quote": st["sentence"]})
    e = g["eligibility"]
    if e["age"]:
        ans["eligibility"].append({"category": "age", "age_min": e["age"]["min"], "age_max": e["age"]["max"], "quote": e["age"]["anchor"]})
    ans["eligibility"].append({"category": "student_status", "value": e["student"]["enum"], "quote": e["student"]["anchor"]})
    ans["eligibility"].append({"category": "country", "mode": e["country"]["mode"], "countries": e["country"]["list"], "quote": e["country"]["anchor"]})
    for x in e["exceptions"]:
        ans["eligibility"].append({"category": "exception", "value": "x", "quote": x["anchor"]})
    for d in g["deliverables"]:
        ans["deliverables"].append({"item": d["key"], "status": d["status"], "condition": "c" if d["status"] == "conditional" else None,
                                    "quote": (d["anchor"] + " " + (d["cond_anchor"] or "")).strip() if False else d["anchor"]})
        if d["status"] == "conditional":
            ans["deliverables"][-1]["quote"] = d["anchor"] + " ... " + d["cond_anchor"]
    if g["conflict"]:
        ans["conflicts"].append({"topic": "deadline", "description": "d", "quote_a": g["deadline_stmts"][0]["sentence"],
                                 "quote_b": g["deadline_stmts"][1]["sentence"]})
    return ans

def selftest():
    notices = jload("notices_dev.json"); gold = jload("gold_dev.json")
    text = {n["id"]: n["text"] for n in notices}
    full = {g["id"]: gold_to_answer(g) for g in gold}
    # 条件つきの引用は 1 文の中の連続した範囲でないと検証で落ちるので、完全な答えの条件つきは本文の文を使う
    for g in gold:
        for d, x in zip(g["deliverables"], full[g["id"]]["deliverables"]):
            if d["status"] == "conditional":
                for sent in text[g["id"]].replace("\n", " ").split(". "):
                    if d["anchor"] in sent and d["cond_anchor"] in sent:
                        x["quote"] = sent.rstrip(".") + "."
                        break
    ver, stats, miss = verify_all(full, notices)
    M, _ = evaluate(gold, ver)
    print("完全な答え: 引用あり %d/%d" % quote_rate(stats), {k: M[k] for k in ("deadline", "elig", "deliv", "all3", "conflict_kept", "false_conflict_notices", "confusion_entries")})
    assert M["all3"][0] == M["all3"][1] and M["conflict_kept"][0] == M["conflict_kept"][1], "完全な答えが 100% にならない"
    empty = {g["id"]: {"id": g["id"]} for g in gold}
    ver0, _, _ = verify_all(empty, notices)
    M0, _ = evaluate(gold, ver0)
    print("空の答え:", {k: M0[k] for k in ("deadline", "elig", "deliv", "all3", "conflict_kept")})
    assert M0["all3"][0] == 0 and M0["conflict_kept"][0] == 0
    # 引用 1 字変更: 各引用の最初の文字を 'Z' に変える -> 引用が本文に無くなり全部落ちる
    bad = copy.deepcopy(full)
    for a in bad.values():
        for sec in ("deadlines", "eligibility", "deliverables"):
            for it in a[sec]:
                it["quote"] = "Z" + it["quote"][1:]
        for it in a["conflicts"]:
            it["quote_a"] = "Z" + it["quote_a"][1:]
    verb, statsb, _ = verify_all(bad, notices)
    Mb, _ = evaluate(gold, verb)
    print("引用 1 字変更: 引用あり %d/%d" % quote_rate(statsb), {k: Mb[k] for k in ("deadline", "elig", "deliv", "all3", "conflict_kept")})
    assert quote_rate(statsb)[0] == 0 and Mb["conflict_kept"][0] == 0
    # 引用は保ち中身を変える: 時間帯 null → 締切が落ちる / 状態を逆にする → 出す物が落ちる / 取り違え: 関係の無い日付を足す
    z = copy.deepcopy(full)
    for a in z.values():
        for it in a["deadlines"]:
            it["timezone"] = None
    verz, _, _ = verify_all(z, notices)
    Mz, _ = evaluate(gold, verz)
    print("時間帯 null:", Mz["deadline"]); assert Mz["deadline"][0] == 0
    w = copy.deepcopy(full)
    for g in gold:
        if g["distractor_dates"]:
            w[g["id"]]["deadlines"].append({"date": g["distractor_dates"][0], "time": None, "timezone": "UTC", "what": "x", "quote": g["deadline_stmts"][0]["sentence"]})
    verw, _, _ = verify_all(w, notices)
    Mw, _ = evaluate(gold, verw)
    print("取り違えの混入:", Mw["confusion_entries"], "= 日付つき案内の数", sum(1 for g in gold if g["distractor_dates"]))
    assert Mw["confusion_entries"][0] == sum(1 for g in gold if g["distractor_dates"])
    # 食い違い 1 個ずつ偽で足す: 罠なしの案内に食い違いを足すと誤検出に数える
    f = copy.deepcopy(full)
    for g in gold:
        if not g["conflict"]:
            s = g["deadline_stmts"][0]["sentence"]
            f[g["id"]]["conflicts"].append({"topic": "deadline", "description": "d", "quote_a": s, "quote_b": s})
    verf, _, _ = verify_all(f, notices)
    Mf, _ = evaluate(gold, verf)
    print("罠なしへ食い違いを足す:", Mf["false_conflict_notices"]); assert Mf["false_conflict_notices"][0] == Mf["false_conflict_notices"][1]
    print("対照 OK")

def pct(a, b):
    return "-" if not b else "%.1f%% (%d/%d)" % (100.0 * a / b, a, b)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--sets", default="dev,test")
    ap.add_argument("--systems", default="llm,baseline")
    a = ap.parse_args()
    if a.selftest:
        selftest(); return
    table = {}
    csv_rows = []
    for sname in a.sets.split(","):
        gold = jload("gold_%s.json" % sname); notices = jload("notices_%s.json" % sname)
        for sysname in a.systems.split(","):
            fn = "%s_out_%s.json" % (sysname, sname)
            if not os.path.exists(P(fn)):
                continue
            raw = jload(fn)
            ver, stats, missing = verify_all(raw, notices)
            M, fails = evaluate(gold, ver)
            M["quote_all"] = quote_rate(stats)
            for sec in SECTIONS:
                M["quote_" + sec] = tuple(stats[sec][::-1][::-1]) if False else (stats[sec][1], stats[sec][0])
            M["missing_notices"] = (missing, len(notices))
            table[(sname, sysname)] = M
            for k, v in M.items():
                if isinstance(v, tuple):
                    csv_rows.append([sname, sysname, k, v[0], "" if v[1] is None else v[1]])
            jdump("failures_%s_%s.json" % (sname, sysname), fails)
    with open(P("results.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["set", "system", "metric", "value", "denominator"]); w.writerows(csv_rows)
    names = [("deadline", "締切 (日付+時間帯。食い違いは両方拾って正)"), ("deadline_time", "締切 (上に時刻も一致)"),
             ("elig", "資格 (年齢・学生・国・例外の全部)"), ("elig_age", "  資格: 年齢"), ("elig_student", "  資格: 学生の区分"),
             ("elig_country", "  資格: 国"), ("elig_exception", "  資格: 例外"),
             ("deliv", "出す物 (全項目の状態が合う)"), ("all3", "3 欄ぜんぶ正"),
             ("quote_all", "引用がそのままある率 (落とす前の全項目)"), ("quote_deadlines", "  締切の引用"), ("quote_eligibility", "  資格の引用"),
             ("quote_deliverables", "  出す物の引用"), ("quote_conflicts", "  食い違いの引用"),
             ("conflict_kept", "食い違いを残した率 (罠あり)"), ("conflict_kept_extend", "  延長"), ("conflict_kept_earlier", "  前倒し"),
             ("conflict_kept_tzshift", "  時間帯だけ変更"),
             ("false_conflict_notices", "食い違いの誤検出 (罠なしの案内で何本)"), ("false_conflict_entries", "  誤検出の項目数"), ("false_conflict_deadline_topic", "  うち「締切」の食い違いと言った案内"),
             ("confusion_notices", "関係の無い日付を締切に入れた案内の数"), ("confusion_entries", "  その項目数"),
             ("deliv_extra_entries", "正解に無い出す物の項目数"), ("exception_extra_entries", "正解に無い例外の項目数"),
             ("missing_notices", "返りに無かった案内 (空の抽出で採点)")]
    cols = sorted(table)
    lines = ["# 結果 (自動生成: evaluate.py)", "",
             "決まりは README.md の「採点の決まり」。dev=合わせ用 24 本・test=測り用 24 本。", ""]
    lines.append("| 指標 | " + " | ".join("%s / %s" % c for c in cols) + " |")
    lines.append("|---|" + "---|" * len(cols))
    for k, label in names:
        cells = []
        for c in cols:
            v = table[c].get(k)
            cells.append("-" if v is None else (pct(*v) if v[1] is not None else str(v[0])))
        lines.append("| %s | %s |" % (label, " | ".join(cells)))
    open(P("results.md"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print("\n".join(lines))

if __name__ == "__main__":
    main()
