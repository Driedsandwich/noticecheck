"""比べる相手: 語の検索と日付の正規表現だけ (LLM を使わない)。
締切 = 「deadline / due / close / by / no later than / until / before」などの語を含む文の日付。
資格 = 年齢の数字・student 系の語・国名・例外の語を含む文。出す物 = 書類名の語を含む文 (optional/if の語で状態を決める)。
食い違い = 締切の語の文から違う日付が 2 つ以上出たとき。引用は文をそのまま写すので、引用率は作りの上 100%。
使い方: python3 -I baseline.py --set dev   (-> baseline_out_dev.json)
"""
import argparse, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import jload, jdump, MONTHS

COUNTRIES = ["United States", "Canada", "United Kingdom", "Japan", "Germany", "India", "Brazil", "Kenya", "Singapore", "Australia"]
TZ_RE = r"(Pacific Time|Eastern Time|AoE|GMT\+5:30|GMT\+9|UTC\+9|UTC|GMT|PST|PDT|EST|EDT|JST|IST|CET|PT|ET)"
MON = r"(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.?"
DATE_RES = [
    (re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b"), lambda m: (int(m[1]), int(m[2]), int(m[3]))),
    (re.compile(MON + r"\s+(\d{1,2}),\s*(\d{4})"), lambda m: (int(m[3]), MONTHS[m[1].lower()], int(m[2]))),
    (re.compile(r"\b(\d{1,2})\s+" + MON + r"\s+(\d{4})"), lambda m: (int(m[3]), MONTHS[m[2].lower()], int(m[1]))),
]
TIME_RE = re.compile(r"\b(\d{1,2}):(\d{2})\s*(a\.m\.|p\.m\.|AM|PM)?")
DL_WORDS = re.compile(r"deadline|\bdue\b|close[sd]?\b|submitted by|no later than|until|before|must be received|apply by", re.I)
ITEMS = {
    "resume": r"resume", "transcript": r"transcript", "personal statement": r"personal statement",
    "letter of recommendation": r"letter of recommendation", "portfolio": r"portfolio", "demo video": r"demo video",
    "GitHub repository": r"github", "proof of enrollment": r"proof of enrollment", "passport": r"passport",
    "parental consent form": r"consent form", "team roster": r"team roster", "statement of financial need": r"financial need",
    "English proficiency test score": r"english proficiency", "budget": r"budget", "cover letter": r"cover letter",
}

def sentences(text):
    out = []
    for line in text.split("\n"):
        line = re.sub(r"^\s*-\s*", "", line).strip()
        if not line:
            continue
        prot = line.replace("a.m.", "a\u2024m\u2024").replace("p.m.", "p\u2024m\u2024")
        for s in re.split(r"(?<=[.!?])\s+(?=[A-Z])", prot):
            if s.strip():
                out.append(s.strip().replace("\u2024", "."))
    return out

def find_dates(s):
    found = []
    for rx, fn in DATE_RES:
        for m in rx.finditer(s):
            y, mo, d = fn(m)
            found.append((m.start(), "%04d-%02d-%02d" % (y, mo, d)))
    found.sort()
    seen, res = set(), []
    for pos, iso in found:
        if iso not in seen:
            seen.add(iso); res.append(iso)
    return res

def to24(m):
    h, mi, ap = int(m.group(1)), int(m.group(2)), m.group(3)
    if ap:
        pm = ap.lower().startswith("p")
        h = h % 12 + (12 if pm else 0)
    return "%02d:%02d" % (h, mi)

def extract(text):
    S = sentences(text)
    r = {"deadlines": [], "eligibility": [], "deliverables": [], "conflicts": []}
    for s in S:
        low = s.lower()
        # --- 締切 ---
        if DL_WORDS.search(s):
            ds = find_dates(s)
            tms = [to24(m) for m in TIME_RE.finditer(s)]
            tzs = [m.group(1) for m in re.finditer(TZ_RE, s)]
            for i, d in enumerate(ds):
                r["deadlines"].append({"date": d, "time": tms[i] if i < len(tms) else (tms[0] if tms else None),
                                       "timezone": tzs[i] if i < len(tzs) else (tzs[0] if tzs else None),
                                       "what": "deadline", "quote": s})
        # --- 資格 ---
        am = re.search(r"between (\d+) and (\d+)|aged (\d+)-(\d+)", s)
        if am:
            g = [x for x in am.groups() if x]
            r["eligibility"].append({"category": "age", "age_min": int(g[0]), "age_max": int(g[1]), "quote": s})
        else:
            m1 = re.search(r"at least (\d+) years", s); m2 = re.search(r"no older than (\d+)", s)
            if m1 or m2:
                r["eligibility"].append({"category": "age", "age_min": int(m1[1]) if m1 else None,
                                         "age_max": int(m2[1]) if m2 else None, "quote": s})
        stu = None
        if "no student status" in low or "non-student" in low:
            stu = "no_requirement"
        elif "undergraduate" in low and "only" in low:
            stu = "undergrad_only"
        elif "recent graduates" in low:
            stu = "students_or_recent_grads"
        elif "enrolled in" in low and "must be" in low:
            stu = "enrolled_degree"
        if stu:
            r["eligibility"].append({"category": "student_status", "value": stu, "quote": s})
        cs = [c for c in COUNTRIES if c in s]
        if cs or "worldwide" in low or "any country" in low:
            if "except" in low:
                mode = "except"
            elif cs:
                mode = "only"
            else:
                mode = "worldwide"
            if "may apply but are not eligible" in low:
                pass
            else:
                r["eligibility"].append({"category": "country", "mode": mode, "countries": cs, "quote": s})
        if re.search(r"may apply with|may still apply|also eligible|may also apply|not eligible|may apply but", low):
            r["eligibility"].append({"category": "exception", "value": s, "quote": s})
        # --- 出す物 ---
        for item, rx in ITEMS.items():
            if re.search(rx, low):
                if re.search(r"optional|not required|may also include|may attach", low):
                    st, cond = "optional", None
                elif re.search(r"\bif\b|only if", low):
                    st, cond = "conditional", re.split(r"\bif\b", s, maxsplit=1, flags=re.I)[-1].strip()
                else:
                    st, cond = "required", None
                r["deliverables"].append({"item": item, "status": st, "condition": cond, "quote": s})
    # --- 食い違い: 違う日付が 2 つ以上 ---
    dls = r["deadlines"]
    for i in range(len(dls)):
        for j in range(i + 1, len(dls)):
            a, b = dls[i], dls[j]
            if a["quote"] != b["quote"] and a["date"] != b["date"]:
                r["conflicts"].append({"topic": "deadline", "description": "different dates",
                                       "quote_a": a["quote"], "quote_b": b["quote"]})
    return r

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", required=True)
    a = ap.parse_args()
    out = {}
    for n in jload("notices_%s.json" % a.set):
        e = extract(n["text"]); e["id"] = n["id"]
        out[n["id"]] = e
    jdump("baseline_out_%s.json" % a.set, out)
    print(a.set, "baseline 案内数", len(out))
