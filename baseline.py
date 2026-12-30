"""募集案内の決まりの読み取り。ブラウザ版は web/rules.mjs。
使い方: python3 -I baseline.py --set dev   (-> baseline_revised_out_dev.json)
"""
import argparse, os, re, sys
from bisect import bisect_right
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import jload, jdump, MONTHS

COUNTRIES = ["United States", "Canada", "United Kingdom", "Japan", "Germany", "India", "Brazil", "Kenya", "Singapore", "Australia"]
AMBIGUOUS_ZONES = ("ist", "cst", "bst")
TZ_RE = (r"(?:UTC|GMT)[+-][0-9]{1,2}(?::[0-9]{2})?(?![0-9:])|"
         r"[a-z]+(?:/[a-z][a-z_+-]*)+\b|"
         r"(?:Pacific (?:Standard |Daylight )?Time|Eastern (?:Standard |Daylight )?Time|"
         r"Japan Standard Time|India Standard Time|Central European Time|Anywhere on Earth|"
         r"UTC|GMT|PST|PDT|EST|EDT|JST|CET|CEST|AoE|PT|ET|Z|"
         + "|".join(AMBIGUOUS_ZONES) + r")\b")
MON = (r"(January|February|March|April|May|June|July|August|September|October|November|December|"
       r"Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sept|Sep|Oct|Nov|Dec)\.?")
DATE_RES = [
    (re.compile(r"\b([0-9]{4})-([0-9]{2})-([0-9]{2})\b"), lambda m: (int(m[1]), int(m[2]), int(m[3]))),
    (re.compile(r"\b" + MON + r"\s+([0-9]{1,2})(?:,\s*|\s+)([0-9]{4})\b", re.I),
     lambda m: (int(m[3]), MONTHS[m[1].lower()], int(m[2]))),
    (re.compile(r"\b([0-9]{1,2})\s+" + MON + r"\s+([0-9]{4})\b", re.I),
     lambda m: (int(m[3]), MONTHS[m[2].lower()], int(m[1]))),
]
TIME = r"([0-9]{1,2}):([0-9]{2})(?:\s*([ap]\.?m\.?)(?![a-z]))?(?![0-9])"
CLOCK = TIME + r"(?:\s*(" + TZ_RE + r"))?"
TIME_AFTER = re.compile(r"^\s*,?\s*(?:at\s+)?(?:\(\s*)?" + CLOCK, re.I)
ZONE_AFTER = re.compile(r"^\s*,?\s*(?:\(\s*)?(" + TZ_RE + r")", re.I)
TIME_BEFORE = re.compile(r"(?<![+\-0-9:])\b" + CLOCK + r"\s*(?:(?:on|by)\s+)?$", re.I)
DL_REFERENCE = re.compile(r"\b(?:after|following|since|past)\s+(?:the\s+)?"
                          r"(?:(?:application|submission)\s+)?deadline\b", re.I)
DL_CUE = re.compile(
    r"\b(?:deadline|due(?!\s+to\b)|"
    r"(?:applications?|submissions?|registration|entries)\s+(?:still\s+)?clos(?:e[sd]?|ing)|"
    r"(?:applications?|submissions?|entries)\s+(?:will\s+)?(?:now\s+)?(?:be\s+)?accepted\s+until|"
    r"submit(?:ted)?\s+(?:[^,;.!?]{0,60}?\s+)?(?:by|before|no later than)|"
    r"(?:apply|register|must be received)\s+(?:by|before|no later than))\b", re.I)
ZONE_ALIASES = {
    "pacific time": "pt", "eastern time": "et", "z": "utc", "gmt": "utc",
    "pacific standard time": "utc-8:00", "pst": "utc-8:00",
    "pacific daylight time": "utc-7:00", "pdt": "utc-7:00",
    "eastern standard time": "utc-5:00", "est": "utc-5:00",
    "eastern daylight time": "utc-4:00", "edt": "utc-4:00",
    "japan standard time": "utc+9:00", "jst": "utc+9:00",
    "india standard time": "utc+5:30",
    "central european time": "utc+1:00", "cet": "utc+1:00", "cest": "utc+2:00",
    "anywhere on earth": "utc-12:00", "aoe": "utc-12:00",
}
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
        protected = re.sub(r"\b[ap]\.m\.", lambda m: m[0].replace(".", "\u2024"), line, flags=re.I)
        start = 0
        for split in re.finditer(r"(?<=[.!?])\s+(?=[A-Z])", protected):
            out.append(line[start:split.start()].strip())
            start = split.end()
        out.append(line[start:].strip())
    return out

def first_date(s):
    found = []
    for rx, fn in DATE_RES:
        match = rx.search(s)
        if match:
            found.append((match.start(), match, fn(match)))
    if not found:
        return None
    _, match, date = min(found, key=lambda item: item[0])
    return match, "%04d-%02d-%02d" % date

def to24(m):
    h, mi, ap = int(m.group(1)), int(m.group(2)), m.group(3)
    if mi > 59 or (not 1 <= h <= 12 if ap else h > 23):
        return None
    if ap:
        pm = ap.lower().startswith("p")
        h = h % 12 + (12 if pm else 0)
    return "%02d:%02d" % (h, mi)

def deadline_value(fragment):
    # A quoted UTC equivalent is evidence for the same deadline.
    fragment = re.split(r"\(\s*(?:equivalent to\b|i\.e\.)|;", fragment, maxsplit=1, flags=re.I)[0]
    found = first_date(fragment)
    if not found:
        return None
    match, date = found
    before, after = fragment[:match.start()], fragment[match.end():]
    pre_clock = TIME_BEFORE.search(before)
    post_clock = TIME_AFTER.match(after)
    clock = pre_clock or post_clock
    start, end = match.span()
    time = zone = None
    if clock:
        time, zone = to24(clock), clock[4]
        if pre_clock:
            start = pre_clock.start()
        else:
            end += post_clock.end()
    else:
        post_zone = ZONE_AFTER.match(after)
        if post_zone:
            zone = post_zone[1]
            end += post_zone.end()
    if after.startswith(")", end - match.end()) and "(" in fragment[start:end]:
        end += 1
    return {"date": date, "time": time, "timezone": zone, "original": fragment[start:end]}

def zone_key(zone):
    if zone is None:
        return None
    zone = zone.lower()
    offset = re.fullmatch(r"(?:utc|gmt)([+-])([0-9]{1,2})(?::([0-9]{2}))?", zone)
    if offset:
        hours, minutes = int(offset[2]), int(offset[3] or 0)
        return "utc" if hours == minutes == 0 else f"utc{offset[1]}{hours}:{minutes:02d}"
    return ZONE_ALIASES.get(zone, zone)

def deadline_instant(value, zone):
    if not value["time"] or not zone or zone in AMBIGUOUS_ZONES:
        return None
    try:
        wall = datetime.fromisoformat(value["date"] + "T" + value["time"])
        if zone == "utc":
            return wall.replace(tzinfo=timezone.utc)
        fixed = re.fullmatch(r"utc([+-])([0-9]{1,2}):([0-9]{2})", zone)
        if fixed:
            hours, minutes = int(fixed[2]), int(fixed[3])
            if hours > 23 or minutes > 59:
                return None
            offset = timedelta(hours=hours, minutes=minutes)
            return (wall - (offset if fixed[1] == "+" else -offset)).replace(tzinfo=timezone.utc)
        region = {"pt": "America/Los_Angeles", "et": "America/New_York"}.get(zone, value["timezone"])
        tz = ZoneInfo(region)
        candidates = {wall.replace(tzinfo=tz, fold=fold).astimezone(timezone.utc) for fold in (0, 1)}
        valid = [instant for instant in candidates if instant.astimezone(tz).replace(tzinfo=None) == wall]
        return valid[0] if len(valid) == 1 else None
    except (ValueError, OverflowError, ZoneInfoNotFoundError):
        return None

def add_deadlines(result, quote):
    masked = DL_REFERENCE.sub(lambda m: " " * len(m[0]), quote)
    cues = list(DL_CUE.finditer(masked))
    for i, cue in enumerate(cues):
        end = cues[i + 1].start() if i + 1 < len(cues) else len(quote)
        value = deadline_value(quote[cue.end():end])
        if value:
            result.append({**value, "what": "deadline", "quote": quote})

def deadline_conflicts(deadlines):
    # Whether two entries differ depends only on date, time and zone, so equal values are compared once.
    groups, members, instants = [], [], {}
    for entry in deadlines:
        zone = zone_key(entry["timezone"])
        value = (entry["date"], entry["time"], zone)
        if value not in instants:
            instants[value] = len(members)
            members.append([])
        groups.append(instants[value])
        members[instants[value]].append(len(groups) - 1)
    values = list(instants)

    def instant(index):  # a named region is looked up under its own spelling
        spelling = deadlines[index]["timezone"]
        key = (groups[index], spelling)
        if key not in cache:
            cache[key] = deadline_instant(deadlines[index], values[groups[index]][2])
        return cache[key]

    cache = {}
    # For every value: the values that differ from it. Only those pairs are visited.
    differs = []
    for ad, at, az in values:
        differs.append([g for g, (bd, bt, bz) in enumerate(values)
                        if ad != bd or (at and bt and at != bt) or (az and bz and az != bz)])
    result = []
    for i, a in enumerate(deadlines):
        if not differs[groups[i]]:
            continue
        if len(differs[groups[i]]) == 1:
            others = members[differs[groups[i]][0]]
        else:
            others = sorted(index for g in differs[groups[i]] for index in members[g])
        for j in others[bisect_right(others, i):]:
            if instant(i) is not None and instant(i) == instant(j):
                continue
            result.append({"topic": "deadline", "description": "different deadline values",
                           "quote_a": a["quote"], "quote_b": deadlines[j]["quote"]})
    return result

def condition_from_quote(quote):
    match = re.search(r"\bif\b[^,;.!?]+", quote, flags=re.I)
    return match[0].strip() if match else None

def extract(text):
    r = {"deadlines": [], "eligibility": [], "deliverables": [], "conflicts": []}
    for s in sentences(text):
        low = s.lower()
        add_deadlines(r["deadlines"], s)
        # --- 資格 ---
        age_text = re.sub(r"\b(?:between \d+ and|at least) \d+\s+"
                          r"(?:(?:team )?members|people|words|years of (?:work |professional )?experience)\b",
                          " ", s, flags=re.I)
        am = re.search(r"between (\d+) and (\d+)|aged (\d+)-(\d+)", age_text)
        if am:
            g = [x for x in am.groups() if x]
            r["eligibility"].append({"category": "age", "age_min": int(g[0]), "age_max": int(g[1]), "quote": s})
        else:
            m1 = re.search(r"at least (\d+) years", age_text); m2 = re.search(r"no older than (\d+)", s)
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
                elif re.search(r"\bif\b", low):
                    st, cond = "conditional", condition_from_quote(s)
                else:
                    st, cond = "required", None
                r["deliverables"].append({"item": item, "status": st, "condition": cond, "quote": s})
    r["conflicts"] = deadline_conflicts(r["deadlines"])
    return r

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", required=True, choices=["dev", "test"])
    ap.add_argument("--output", help="write JSON to this path")
    a = ap.parse_args()
    out = {}
    for n in jload("notices_%s.json" % a.set):
        e = extract(n["text"]); e["id"] = n["id"]
        out[n["id"]] = e
    jdump(a.output or "baseline_revised_out_%s.json" % a.set, out)
    print(a.set, "baseline 案内数", len(out))
