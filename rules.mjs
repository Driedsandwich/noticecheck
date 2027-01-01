import { ambiguousZoneAbbreviations, deadlineInstant, zoneKey } from "./time.mjs";

// Keep the output schema and extraction rules in sync with baseline.py.
const countries = ["United States", "Canada", "United Kingdom", "Japan", "Germany", "India", "Brazil", "Kenya", "Singapore", "Australia"];
const monthNames = "january february march april may june july august september october november december".split(" ");
const months = new Map(monthNames.flatMap((month, i) => [[month, i + 1], [month.slice(0, 3), i + 1]]));
months.set("sept", 9);

const zone = String.raw`(?:UTC|GMT)[+-][0-9]{1,2}(?::[0-9]{2})?(?![0-9:])|[a-z]+(?:/[a-z][a-z_+-]*)+\b|(?:Pacific (?:Standard |Daylight )?Time|Eastern (?:Standard |Daylight )?Time|Japan Standard Time|India Standard Time|Central European Time|Anywhere on Earth|UTC|GMT|PST|PDT|EST|EDT|JST|CET|CEST|AoE|PT|ET|Z|${ambiguousZoneAbbreviations})\b`;
const month = String.raw`(January|February|March|April|May|June|July|August|September|October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sept|Sep|Oct|Nov|Dec)\.?`;
const dates = [
  [/\b([0-9]{4})-([0-9]{2})-([0-9]{2})\b/, ([, y, m, d]) => [y, m, d]],
  [new RegExp(String.raw`\b${month}\s+([0-9]{1,2})(?:,\s*|\s+)([0-9]{4})\b`, "i"),
    ([, m, d, y]) => [y, months.get(m.toLowerCase()), d]],
  [new RegExp(String.raw`\b([0-9]{1,2})\s+${month}\s+([0-9]{4})\b`, "i"),
    ([, d, m, y]) => [y, months.get(m.toLowerCase()), d]],
];
const time = String.raw`([0-9]{1,2}):([0-9]{2})(?:\s*([ap]\.?m\.?)(?![a-z]))?(?![0-9])`;
const clock = String.raw`${time}(?:\s*(${zone}))?`;
const timeAfter = new RegExp(String.raw`^\s*,?\s*(?:at\s+)?(?:\(\s*)?${clock}`, "i");
const zoneAfter = new RegExp(String.raw`^\s*,?\s*(?:\(\s*)?(${zone})`, "i");
const timeBefore = new RegExp(String.raw`(?<![+\-0-9:])\b${clock}\s*(?:(?:on|by)\s+)?$`, "i");
const deadlineReference = /\b(?:after|following|since|past)\s+(?:the\s+)?(?:(?:application|submission)\s+)?deadline\b/gi;
const deadlineCue = /\b(?:deadline|due(?!\s+to\b)|(?:applications?|submissions?|registration|entries)\s+(?:still\s+)?clos(?:e[sd]?|ing)|(?:applications?|submissions?|entries)\s+(?:will\s+)?(?:now\s+)?(?:be\s+)?accepted\s+until|submit(?:ted)?\s+(?:[^,;.!?]{0,60}?\s+)?(?:by|before|no later than)|(?:apply|register|must be received)\s+(?:by|before|no later than))\b/gi;
const deliverables = [
  ["resume", /resume/], ["transcript", /transcript/], ["personal statement", /personal statement/],
  ["letter of recommendation", /letter of recommendation/], ["portfolio", /portfolio/], ["demo video", /demo video/],
  ["GitHub repository", /github/], ["proof of enrollment", /proof of enrollment/], ["passport", /passport/],
  ["parental consent form", /consent form/], ["team roster", /team roster/], ["statement of financial need", /financial need/],
  ["English proficiency test score", /english proficiency/], ["budget", /budget/], ["cover letter", /cover letter/],
];

const pad = (value, length = 2) => String(value).padStart(length, "0");

function sentences(text) {
  const result = [];
  for (const raw of text.split("\n")) {
    const line = raw.replace(/^\s*-\s*/, "").trim();
    if (!line) continue;
    const protectedLine = line.replace(/\b[ap]\.m\./gi, (part) => part.replaceAll(".", "\u2024"));
    let start = 0;
    for (const split of protectedLine.matchAll(/(?<=[.!?])\s+(?=[A-Z])/g)) {
      result.push(line.slice(start, split.index).trim());
      start = split.index + split[0].length;
    }
    result.push(line.slice(start).trim());
  }
  return result;
}

function firstDate(fragment) {
  let found = null;
  for (const [pattern, parts] of dates) {
    const match = pattern.exec(fragment);
    if (match && (!found || match.index < found.match.index)) {
      const [year, month, day] = parts(match);
      found = { match, date: `${pad(year, 4)}-${pad(month)}-${pad(day)}` };
    }
  }
  return found;
}

function to24([, hours, minutes, ampm]) {
  let hour = Number(hours);
  if (Number(minutes) > 59 || (ampm ? hour < 1 || hour > 12 : hour > 23)) return null;
  if (ampm) hour = (hour % 12) + (ampm.toLowerCase().startsWith("p") ? 12 : 0);
  return `${pad(hour)}:${minutes}`;
}

export function deadlineValue(fragment) {
  fragment = fragment.split(/\(\s*(?:equivalent to\b|i\.e\.)|;/i, 1)[0];
  const found = firstDate(fragment);
  if (!found) return null;
  const { match, date } = found;
  let start = match.index;
  let end = start + match[0].length;
  const after = fragment.slice(end);
  const preClock = timeBefore.exec(fragment.slice(0, start));
  const postClock = timeAfter.exec(after);
  const timeMatch = preClock || postClock;
  let time = null;
  let timezone = null;
  if (timeMatch) {
    time = to24(timeMatch);
    timezone = timeMatch[4] ?? null;
    if (preClock) start = preClock.index;
    else end += postClock[0].length;
  } else {
    const postZone = zoneAfter.exec(after);
    if (postZone) {
      timezone = postZone[1];
      end += postZone[0].length;
    }
  }
  if (fragment[end] === ")" && fragment.slice(start, end).includes("(")) end++;
  return { date, time, timezone, original: fragment.slice(start, end) };
}

function addDeadlines(result, quote) {
  const masked = quote.replace(deadlineReference, (part) => " ".repeat(part.length));
  const cues = [...masked.matchAll(deadlineCue)];
  for (const [i, cue] of cues.entries()) {
    const value = deadlineValue(quote.slice(cue.index + cue[0].length, cues[i + 1]?.index));
    if (value) result.push({ ...value, what: "deadline", quote });
  }
}

function deadlineConflicts(deadlines) {
  const result = [];
  for (const [i, a] of deadlines.entries()) {
    for (const b of deadlines.slice(i + 1)) {
      const az = zoneKey(a.timezone);
      const bz = zoneKey(b.timezone);
      if (a.date !== b.date || (a.time && b.time && a.time !== b.time) || (az && bz && az !== bz)) {
        const instant = deadlineInstant(a);
        if (instant !== null && instant === deadlineInstant(b)) continue;
        result.push({ topic: "deadline", description: "different deadline values", quote_a: a.quote, quote_b: b.quote });
      }
    }
  }
  return result;
}

export function conditionFromQuote(quote) {
  return /\bif\b[^,;.!?]+/i.exec(quote)?.[0].trim() ?? null;
}

function addEligibility(result, quote, low) {
  const ageText = quote.replace(
    /\b(?:between \d+ and|at least) \d+\s+(?:(?:team )?members|people|words|years of (?:work |professional )?experience)\b/gi,
    " ",
  );
  const age = /between (\d+) and (\d+)|aged (\d+)-(\d+)/.exec(ageText);
  if (age) {
    const [age_min, age_max] = age.slice(1).filter(Boolean).map(Number);
    result.push({ category: "age", age_min, age_max, quote });
  } else {
    const min = /at least (\d+) years/.exec(ageText);
    const max = /no older than (\d+)/.exec(quote);
    if (min || max) result.push({ category: "age", age_min: min ? Number(min[1]) : null, age_max: max ? Number(max[1]) : null, quote });
  }

  let student = null;
  if (low.includes("no student status") || low.includes("non-student")) student = "no_requirement";
  else if (low.includes("undergraduate") && low.includes("only")) student = "undergrad_only";
  else if (low.includes("recent graduates")) student = "students_or_recent_grads";
  else if (low.includes("enrolled in") && low.includes("must be")) student = "enrolled_degree";
  if (student) result.push({ category: "student_status", value: student, quote });

  const listed = countries.filter((country) => quote.includes(country));
  if ((listed.length || low.includes("worldwide") || low.includes("any country")) && !low.includes("may apply but are not eligible")) {
    const mode = low.includes("except") ? "except" : listed.length ? "only" : "worldwide";
    result.push({ category: "country", mode, countries: listed, quote });
  }
  if (/may apply with|may still apply|also eligible|may also apply|not eligible|may apply but/.test(low)) {
    result.push({ category: "exception", value: quote, quote });
  }
}

export function extract(text) {
  const result = { deadlines: [], eligibility: [], deliverables: [], conflicts: [] };
  for (const quote of sentences(text)) {
    const low = quote.toLowerCase();
    addDeadlines(result.deadlines, quote);
    addEligibility(result.eligibility, quote, low);
    for (const [item, pattern] of deliverables) {
      if (!pattern.test(low)) continue;
      const optional = /optional|not required|may also include|may attach/.test(low);
      const conditional = !optional && /\bif\b/.test(low);
      const status = optional ? "optional" : conditional ? "conditional" : "required";
      result.deliverables.push({ item, status, condition: conditional ? conditionFromQuote(quote) : null, quote });
    }
  }
  result.conflicts = deadlineConflicts(result.deadlines);
  return result;
}
