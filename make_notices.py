"""架空の募集の案内 48 本を台本で作る (英語・ASCII)。種は固定。正解は台本が知っている。
出力: notices_dev.json / notices_test.json (id と text だけ) と gold_dev.json / gold_test.json (正解)。
実行後に機械の自己検査を当て、数だけを出す (本文は出さない)。
"""
import random, datetime as dt, re, sys
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from common import jdump, canon_tz, TZ_OFFSET, contains_ws

SEED = 324
R = random.Random(SEED)

MONTH_NAMES = ["January", "February", "March", "April", "May", "June", "July", "August",
               "September", "October", "November", "December"]

def fmt_date(d, style):
    if style == 0:
        return "%s %d, %d" % (MONTH_NAMES[d.month - 1], d.day, d.year)
    if style == 1:
        return "%d %s %d" % (d.day, MONTH_NAMES[d.month - 1], d.year)
    if style == 2:
        return "%s %d, %d" % (MONTH_NAMES[d.month - 1][:3] + ".", d.day, d.year) if d.month != 5 else "May %d, %d" % (d.day, d.year)
    return d.strftime("%Y-%m-%d")

def fmt_time(hhmm, style):
    h, m = map(int, hhmm.split(":"))
    if style == 2:
        return "%02d:%02d" % (h, m)
    ap = "AM" if h < 12 else "PM"
    h12 = h % 12 or 12
    if style == 0:
        return "%d:%02d %s" % (h12, m, "a.m." if ap == "AM" else "p.m.")
    return "%d:%02d %s" % (h12, m, ap)

TZ_DISP = {"PT": ["PT", "PST", "Pacific Time"], "ET": ["ET", "EST", "Eastern Time"],
           "UTC": ["UTC", "GMT"], "+9": ["JST", "GMT+9", "UTC+9"], "+5:30": ["IST", "GMT+5:30"],
           "+1": ["CET"], "AOE": ["AoE"]}
TIMES = ["23:59", "17:00", "12:00", "09:00", "18:00", "23:00", "14:30"]

def to_utc(d, hhmm, tz):
    h, m = map(int, hhmm.split(":"))
    base = dt.datetime(d.year, d.month, d.day, h, m)
    u = base - dt.timedelta(hours=TZ_OFFSET[tz])
    return u.date(), "%02d:%02d" % (u.hour, u.minute)

ORGS = ["Northwind Foundation", "Harbor Institute", "Lumen Labs", "Cedar Valley Trust", "Orbit Collective",
        "Pioneer Society", "Tidewater Fund", "Granite Peak Academy", "Meridian Council", "Fernhill Network",
        "Atlas Open Programme", "Bluebird Alliance"]
KINDS = [("Scholarship", "scholarship"), ("Hackathon", "hackathon"), ("Fellowship", "fellowship"),
         ("Training Program", "training program"), ("Research Grant", "research grant"), ("Summer School", "summer school")]
ADJ = ["Open Science", "Climate Data", "Civic Tech", "Quantum Futures", "Ocean Health", "Young Engineers",
       "Digital Humanities", "Rural Access", "Robotics", "Public Health", "Language Tech", "Clean Energy"]
FLUFF = [
    "Past recipients have gone on to join research labs and early-stage startups.",
    "The award includes a ${amt} grant and access to a mentor network.",
    "Participants work on real problems proposed by community partners.",
    "Sessions are taught by volunteers from industry and academia.",
    "Recipients are asked to share a short public summary of their work at the end of the year.",
    "More than {n} people took part in the previous edition.",
    "Travel support of up to ${amt} is available for selected participants.",
]
COUNTRIES = ["United States", "Canada", "United Kingdom", "Japan", "Germany", "India", "Brazil", "Kenya",
             "Singapore", "Australia"]

STUDENT_T = {
    "enrolled_degree": ("Applicants must be currently enrolled in a degree program at an accredited university.",
                        "currently enrolled in a degree program"),
    "undergrad_only": ("Only full-time undergraduate students may apply.", "full-time undergraduate students"),
    "students_or_recent_grads": ("Open to enrolled students and recent graduates (within 12 months of graduation).",
                                 "enrolled students and recent graduates"),
    "no_requirement": ("No student status is required; professionals and hobbyists are welcome.",
                       "No student status is required"),
}

DELIV = {
    "resume": "a current resume", "transcript": "an unofficial transcript",
    "statement": "a personal statement (maximum 500 words)", "recommendation": "one letter of recommendation",
    "portfolio": "a link to your portfolio", "demo": "a 2-minute demo video",
    "repo": "a link to your public GitHub repository", "enrollment": "your proof of enrollment",
    "passport": "a copy of your passport", "consent": "a signed parental consent form",
    "roster": "a team roster", "financial": "a statement of financial need",
    "english": "an English proficiency test score", "budget": "a one-page budget", "cover": "a cover letter",
}
ANCHOR = {
    "resume": "current resume", "transcript": "unofficial transcript", "statement": "personal statement",
    "recommendation": "letter of recommendation", "portfolio": "link to your portfolio", "demo": "2-minute demo video",
    "repo": "public GitHub repository", "enrollment": "proof of enrollment", "passport": "copy of your passport",
    "consent": "signed parental consent form", "roster": "team roster", "financial": "statement of financial need",
    "english": "English proficiency test score", "budget": "one-page budget", "cover": "cover letter",
}
COND = {  # key: (condition clause as written, anchor)
    "passport": ("you are applying from outside your country of citizenship", "applying from outside your country of citizenship"),
    "consent": ("you are under 18", "under 18"),
    "roster": ("you apply as a team", "apply as a team"),
    "financial": ("you are applying for the need-based award", "need-based award"),
    "english": ("English is not your first language", "not your first language"),
}
PLAIN = [k for k in DELIV if k not in COND]

def cap(s):
    return s[0].upper() + s[1:]

def join_list(xs):
    if len(xs) == 1:
        return xs[0]
    if len(xs) == 2:
        return "%s and %s" % tuple(xs)
    return ", ".join(xs[:-1]) + ", and " + xs[-1]

def rand_date(lo, hi):
    return lo + dt.timedelta(days=R.randint(0, (hi - lo).days))

def build(idx, kind_conflict, lure):
    """1 本分。kind_conflict: None|extend|earlier|tzshift  lure: reminder|announce_shift|session|none"""
    g = {"idx": idx}
    org = R.choice(ORGS)
    kname, klow = R.choice(KINDS)
    name = "%s %s" % (R.choice(ADJ), kname)
    ds = R.randint(0, 3)   # 日付の書き方
    ts = R.randint(0, 2)   # 時刻の書き方
    # --- 締切 ---
    d0 = rand_date(dt.date(2026, 12, 1), dt.date(2027, 4, 30))
    t0 = R.choice(TIMES)
    z0 = R.choice(list(TZ_DISP))
    z0disp = R.choice(TZ_DISP[z0])
    def stmt(role, d, t, z, zdisp):
        return {"role": role, "date": d.isoformat(), "time": t, "tz": z, "tzdisp": zdisp,
                "datestr": fmt_date(d, ds), "timestr": fmt_time(t, ts), "alts": []}
    main = stmt("main", d0, t0, z0, z0disp)
    core_t = [
        "Applications must be submitted by {T} {Z} on {D}",
        "The application deadline is {D} at {T} {Z}",
        "Applications close on {D}, {T} {Z}",
        "All materials are due no later than {T} {Z} on {D}",
        "Submit your entry before {D}, {T} {Z}",
    ]
    def render_deadline(s, tmpl):
        return tmpl.format(D=s["datestr"], T=s["timestr"], Z=s["tzdisp"])
    dl_core = render_deadline(main, R.choice(core_t))
    conv = ""
    if z0 != "UTC" and R.random() < 0.25:
        ud, ut = to_utc(d0, t0, z0)
        main["alts"].append({"date": ud.isoformat(), "time": ut, "tz": "UTC"})
        conv = " (equivalent to %s UTC on %s)" % (ut, fmt_date(ud, ds))
        main["conv_datestr"] = fmt_date(ud, ds)
    dl_sent = dl_core + conv + "."
    if R.random() < 0.4:
        dl_sent += " Late submissions will not be considered."
    stmts = [main]
    main["sentence"] = dl_sent
    g["deadline_stmts"] = stmts
    # --- 関係の無い日付 (本文) ---
    distractors = []   # (iso, rendered)
    key_sents = [dl_sent]
    a_date = d0 + dt.timedelta(days=R.randint(16, 40))
    s_date = a_date + dt.timedelta(days=R.randint(14, 60))
    w_date = d0 - dt.timedelta(days=R.randint(7, 21))
    ann_t = [
        "Winners will be announced on {A}.",
        "Finalists will be notified by {A}.",
        "Decisions will be sent on {A}, about three weeks after the deadline.",
    ]
    start_t = ["The program begins on {S}.", "Awardees are expected to attend orientation on {S}."]
    sess_t = ["An online information session will be held on {W} at {T2} {Z2}."]
    use_ann = lure == "announce_shift" or R.random() < 0.8
    use_start = R.random() < 0.6
    use_sess = lure == "session" or R.random() < 0.4
    if use_ann:
        key_sents.append(R.choice(ann_t).format(A=fmt_date(a_date, ds)))
        distractors.append(a_date)
    if use_start:
        key_sents.append(R.choice(start_t).format(S=fmt_date(s_date, ds)))
        distractors.append(s_date)
    if use_sess:
        z2 = R.choice(list(TZ_DISP))
        key_sents.append(sess_t[0].format(W=fmt_date(w_date, ds), T2=fmt_time(R.choice(["16:00", "10:00", "19:00"]), ts),
                                         Z2=R.choice(TZ_DISP[z2])))
        distractors.append(w_date)
    R.shuffle(key_sents)
    # --- 追記 ---
    update = None
    updd = d0 - dt.timedelta(days=R.randint(5, 30))
    ustamp = "%s %d" % (MONTH_NAMES[updd.month - 1][:3], updd.day)
    if kind_conflict in ("extend", "earlier"):
        shift = R.randint(3, 10) if kind_conflict == "extend" else -R.randint(2, 5)
        d1 = d0 + dt.timedelta(days=shift)
        t1 = t0 if R.random() < 0.6 else R.choice(TIMES)
        s1 = stmt("update", d1, t1, z0, z0disp)
        if kind_conflict == "extend":
            tm = R.choice(["Update (%s): The deadline has been extended to {T} {Z} on {D}.",
                           "UPDATE (%s): Applications will now be accepted until {D}, {T} {Z}."])
        else:
            tm = R.choice(["Correction (%s): Due to venue constraints, the deadline is now {D} at {T} {Z}.",
                           "Update (%s): The application deadline has been moved up to {T} {Z} on {D}."])
        update = (tm % ustamp).format(D=s1["datestr"], T=s1["timestr"], Z=s1["tzdisp"])
        s1["sentence"] = update
        stmts.append(s1)
    elif kind_conflict == "tzshift":
        z1 = R.choice([z for z in TZ_DISP if z != z0 and (TZ_OFFSET[z] != TZ_OFFSET[z0])])
        z1disp = R.choice(TZ_DISP[z1])
        s1 = stmt("update", d0, t0, z1, z1disp)
        update = ("Update (%s): To avoid confusion, the deadline is {T} {Z} on {D}." % ustamp).format(
            D=s1["datestr"], T=s1["timestr"], Z=s1["tzdisp"])
        s1["sentence"] = update
        stmts.append(s1)
    elif lure == "reminder":
        update = "Reminder (%s): applications still close on %s at %s %s." % (ustamp, main["datestr"], main["timestr"], z0disp)
    elif lure == "announce_shift":
        a2 = a_date + dt.timedelta(days=R.randint(5, 12))
        update = "Update (%s): The results announcement has moved from %s to %s." % (ustamp, fmt_date(a_date, ds), fmt_date(a2, ds))
        distractors.append(a2)
    elif lure == "session":
        update = "Update (%s): The information session on %s has been cancelled; slides will be posted online." % (ustamp, fmt_date(w_date, ds))
    g["conflict"] = kind_conflict is not None
    g["conflict_kind"] = kind_conflict
    g["lure"] = lure if kind_conflict is None else None
    g["update_sentence"] = update
    g["distractor_dates"] = sorted(set(d.isoformat() for d in distractors))
    # --- 資格 ---
    elig = {}
    age = None
    if R.random() < 0.7:
        kind = R.choice(["range", "min", "max", "aged"])
        a = R.choice([16, 18, 19, 21]); b = R.choice([24, 25, 29, 30, 35])
        if kind == "range":
            age = {"min": a, "max": b, "sent": "Applicants must be between %d and %d years old." % (a, b), "anchor": "between %d and %d years old" % (a, b)}
        elif kind == "min":
            age = {"min": a, "max": None, "sent": "You must be at least %d years old at the time of application." % a, "anchor": "at least %d years old" % a}
        elif kind == "max":
            age = {"min": None, "max": b, "sent": "Open to applicants who are no older than %d." % b, "anchor": "no older than %d" % b}
        else:
            age = {"min": a, "max": b, "sent": "Participants aged %d-%d are eligible." % (a, b), "anchor": "aged %d-%d" % (a, b)}
    elig["age"] = age
    senum = R.choice(list(STUDENT_T))
    elig["student"] = {"enum": senum, "sent": STUDENT_T[senum][0], "anchor": STUDENT_T[senum][1]}
    cmode = R.choice(["only", "only", "except", "worldwide", "citizen"])
    cs = R.sample(COUNTRIES, 3)
    if cmode == "only":
        L = cs[:R.randint(1, 3)]
        elig["country"] = {"mode": "only", "list": [c.lower() for c in L],
                           "sent": "Open to residents of the following countries: %s." % ", ".join(L),
                           "anchor": "following countries: %s" % ", ".join(L)}
    elif cmode == "citizen":
        L = cs[:1]
        elig["country"] = {"mode": "only", "list": [L[0].lower()],
                           "sent": "Applicants must be citizens or permanent residents of %s." % L[0],
                           "anchor": "citizens or permanent residents of %s" % L[0]}
    elif cmode == "except":
        L = cs[:R.randint(1, 2)]
        elig["country"] = {"mode": "except", "list": [c.lower() for c in L],
                           "sent": "Open to applicants worldwide, except residents of %s." % join_list(L),
                           "anchor": "except residents of %s" % join_list(L)}
    else:
        elig["country"] = {"mode": "worldwide", "list": [], "sent": "Applicants from any country may apply.", "anchor": "from any country"}
    exc_pool = []
    if age and age["min"]:
        exc_pool.append(("Applicants aged %d to %d may apply with written parental consent." % (age["min"] - 2, age["min"] - 1), "with written parental consent"))
    if age and age["max"]:
        exc_pool.append(("Applicants over %d may still apply if they are first-year graduate students." % age["max"], "first-year graduate students"))
    if senum == "enrolled_degree":
        exc_pool.append(("Applicants who graduated within the last six months are also eligible.", "graduated within the last six months"))
    if senum == "undergrad_only":
        exc_pool.append(("Students in a combined bachelor's/master's program may also apply.", "combined bachelor's/master's program"))
    if elig["country"]["mode"] == "only":
        exc_pool.append(("Residents of %s may apply but are not eligible for the cash prize." % cs[2], "may apply but are not eligible for the cash prize"))
    exc_pool.append(("Previous award winners are not eligible to apply again.", "Previous award winners are not eligible"))
    exceptions = []
    if R.random() < 0.55:
        for e in R.sample(exc_pool, R.choice([1, 1, 2]) if len(exc_pool) > 1 else 1):
            exceptions.append({"sent": e[0], "anchor": e[1]})
    elig["exceptions"] = exceptions
    g["eligibility"] = elig
    # --- 出す物 ---
    ncond = R.choice([0, 1, 1, 2])
    nreq = R.randint(2, 3)
    nopt = R.randint(1, 2)
    cond_keys = R.sample(list(COND), ncond)
    plain = R.sample(PLAIN, nreq + nopt)
    deliv = []
    for k in plain[:nreq]:
        deliv.append({"key": k, "status": "required", "anchor": ANCHOR[k], "cond_anchor": None})
    for k in plain[nreq:]:
        deliv.append({"key": k, "status": "optional", "anchor": ANCHOR[k], "cond_anchor": None})
    for k in cond_keys:
        deliv.append({"key": k, "status": "conditional", "anchor": ANCHOR[k], "cond_anchor": COND[k][1]})
    g["deliverables"] = deliv
    mat_sents = []
    reqs = [d for d in deliv if d["status"] == "required"]
    if R.random() < 0.5 and len(reqs) >= 2:
        mat_sents.append("Required materials: %s." % join_list([DELIV[d["key"]] for d in reqs]))
    else:
        for d in reqs:
            mat_sents.append(R.choice(["You must submit %s.", "Each application must include %s.",
                                       "Applicants are required to provide %s."]) % DELIV[d["key"]])
    for d in deliv:
        if d["status"] == "optional":
            X = DELIV[d["key"]]
            mat_sents.append(R.choice([("You may also include %s (optional)." % X),
                                       ("%s is optional but encouraged." % cap(X)),
                                       ("Applicants may attach %s, though it is not required." % X)]))
        elif d["status"] == "conditional":
            X = DELIV[d["key"]]; c = COND[d["key"]][0]
            mat_sents.append(R.choice([("If %s, you must also submit %s." % (c, X)),
                                       ("%s is required only if %s." % (cap(X), c))]))
    R.shuffle(mat_sents)
    # --- 組み立て ---
    intro = "%s is pleased to announce the %s, a %s for people working on %s." % (
        org, name, klow, R.choice(["open data", "community health", "education access", "energy systems", "language tools"]))
    fl = [f.format(amt="{:,}".format(R.choice([1000, 2000, 5000, 7500])), n=R.choice([200, 450, 800])) for f in R.sample(FLUFF, 2)]
    elig_sents = []
    if age: elig_sents.append(age["sent"])
    elig_sents.append(elig["student"]["sent"])
    elig_sents.append(elig["country"]["sent"])
    for e in exceptions: elig_sents.append(e["sent"])
    R.shuffle(elig_sents)
    headers = R.random() < 0.5
    bullets = R.random() < 0.4
    def block(title, sents):
        if bullets:
            body = "\n".join("- " + s for s in sents)
        else:
            body = " ".join(sents)
        return ("%s\n" % title if headers else "") + body
    secs = [block("Who can apply", elig_sents), block("What to submit", mat_sents), block("Key dates", key_sents)]
    R.shuffle(secs)
    parts = [name, intro + " " + fl[0], *secs, fl[1]]
    if update:
        parts.append(update)
    g["text"] = "\n\n".join(parts)
    g["org"] = org
    return g

def main():
    # 各半分 24 本: 食い違い 10 (extend 4・earlier 3・tzshift 3) + 罠なし 14 (reminder 3・announce_shift 3・session 3・none 5)
    def half_plan():
        plan = [("extend", None)] * 4 + [("earlier", None)] * 3 + [("tzshift", None)] * 3 + \
               [(None, "reminder")] * 3 + [(None, "announce_shift")] * 3 + [(None, "session")] * 3 + [(None, "none")] * 5
        R.shuffle(plan)
        return plan
    out = {"dev": [], "test": []}
    n = 0
    for sname in ("dev", "test"):
        for kc, lure in half_plan():
            n += 1
            g = build(n, kc, lure)
            g["id"] = "n%02d" % n
            g["set"] = sname
            out[sname].append(g)
    # 自己検査 (数だけ出す)
    chk = {"anchor_in_text": 0, "anchor_total": 0, "distractor_overlap": 0, "conflict_not_differ": 0,
           "mixed_status_sentence": 0, "update_in_text": 0}
    for sname in out:
        for g in out[sname]:
            t = g["text"]
            anchors = []
            e = g["eligibility"]
            if e["age"]: anchors.append(e["age"]["anchor"])
            anchors += [e["student"]["anchor"], e["country"]["anchor"]] + [x["anchor"] for x in e["exceptions"]]
            for d in g["deliverables"]:
                anchors.append(d["anchor"])
                if d["cond_anchor"]: anchors.append(d["cond_anchor"])
            for s in g["deadline_stmts"]:
                anchors.append(s["sentence"])
            for a in anchors:
                chk["anchor_total"] += 1
                chk["anchor_in_text"] += contains_ws(t, a)
            gold_dates = set()
            for s in g["deadline_stmts"]:
                gold_dates.add(s["date"]); gold_dates.update(x["date"] for x in s["alts"])
            if gold_dates & set(g["distractor_dates"]):
                chk["distractor_overlap"] += 1
            if g["conflict"]:
                a, b = g["deadline_stmts"][0], g["deadline_stmts"][1]
                if (a["date"], a["tz"]) == (b["date"], b["tz"]):
                    chk["conflict_not_differ"] += 1
            if g["update_sentence"] and g["update_sentence"] in t:
                chk["update_in_text"] += 1
            # 1 文に必須・任意・条件つきの混在が無いか: 出す物の文ごとに、含まれる項目の status が 1 種類
            for sent in re.split(r"(?<=[.])\s+|\n", t):
                st = {d["status"] for d in g["deliverables"] if d["anchor"] in sent}
                if len(st) > 1:
                    chk["mixed_status_sentence"] += 1
    for sname in out:
        jdump("notices_%s.json" % sname, [{"id": g["id"], "text": g["text"]} for g in out[sname]])
        jdump("gold_%s.json" % sname, out[sname])
    print("generated", {k: len(v) for k, v in out.items()})
    print("self-check", chk)
    print("conflicts", {k: sum(g["conflict"] for g in v) for k, v in out.items()})
    print("with_age", sum(1 for v in out.values() for g in v if g["eligibility"]["age"]),
          "with_exc", sum(1 for v in out.values() for g in v if g["eligibility"]["exceptions"]),
          "with_conv", sum(1 for v in out.values() for g in v if g["deadline_stmts"][0]["alts"]),
          "cond_items", sum(1 for v in out.values() for g in v for d in g["deliverables"] if d["status"] == "conditional"))

if __name__ == "__main__":
    main()
