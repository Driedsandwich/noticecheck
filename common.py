"""共通部品: 時間帯の別名寄せ・空白正規化・日付解析・JSON 読み書き。標準ライブラリのみ。"""
import json, re, os, hashlib

HERE = os.path.dirname(os.path.abspath(__file__))

def P(name):
    return os.path.join(HERE, name)

def jload(name):
    with open(P(name), encoding="utf-8") as f:
        return json.load(f)

def jdump(name, obj):
    with open(P(name), "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)

def sha(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()

def norm_ws(s):
    return re.sub(r"\s+", " ", s or "").strip()

# --- 時間帯: 別名を同じ群に寄せる。null/空/知らない語は None (誤) ---
TZ_GROUPS = {
    "PT": ["pt", "pst", "pdt", "pacific", "pacific time", "pacific standard time"],
    "ET": ["et", "est", "edt", "eastern", "eastern time", "eastern standard time"],
    "UTC": ["utc", "gmt", "utc+0", "gmt+0", "utc+00:00", "gmt+00:00", "z", "utc+0:00"],
    "+9": ["utc+9", "gmt+9", "jst", "japan standard time", "utc+09:00", "gmt+09:00", "utc+9:00", "gmt+9:00"],
    "+5:30": ["ist", "utc+5:30", "gmt+5:30", "utc+05:30", "gmt+05:30", "india standard time"],
    "+1": ["cet", "utc+1", "gmt+1", "central european time", "utc+01:00", "gmt+01:00"],
    "AOE": ["aoe", "anywhere on earth", "utc-12", "gmt-12"],
}
_TZ_LOOKUP = {a: k for k, v in TZ_GROUPS.items() for a in v}

def canon_tz(s):
    if not s or not isinstance(s, str):
        return None
    t = re.sub(r"[\s\(\)\.]+", " ", s.strip().lower()).strip()
    t = re.sub(r"\s*([+-])\s*", r"\1", t)
    if t in ("null", "none", "n/a", ""):
        return None
    return _TZ_LOOKUP.get(t)

TZ_OFFSET = {"PT": -8.0, "ET": -5.0, "UTC": 0.0, "+9": 9.0, "+5:30": 5.5, "+1": 1.0, "AOE": -12.0}

MONTHS = {m: i + 1 for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july", "august",
     "september", "october", "november", "december"])}
for _m, _i in list(MONTHS.items()):
    MONTHS[_m[:3]] = _i
MONTHS["sept"] = 9

def to_iso_date(s):
    """LLM 返りの日付 (YYYY-MM-DD 想定) を ISO に。読めなければ None。"""
    if not s or not isinstance(s, str):
        return None
    m = re.search(r"(\d{4})-(\d{1,2})-(\d{1,2})", s)
    if m:
        return "%04d-%02d-%02d" % tuple(int(x) for x in m.groups())
    return None

def to_hhmm(s):
    if not s or not isinstance(s, str):
        return None
    m = re.search(r"(\d{1,2}):(\d{2})", s)
    if not m:
        return None
    return "%02d:%02d" % (int(m.group(1)), int(m.group(2)))

def contains_ws(hay, needle):
    """空白の違いだけ許して部分一致 (大文字小文字は区別する)。空の needle は偽。"""
    n = norm_ws(needle)
    if not n:
        return False
    return n in norm_ws(hay)
