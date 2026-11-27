const day = 86_400_000;
const minute = 60_000;
const regionalZones = new Map([["pt", "America/Los_Angeles"], ["et", "America/New_York"]]);
const ambiguousZones = new Map([["IST", " (India / Ireland / Israel)"], ["CST", ""], ["BST", ""]]);
export const ambiguousZoneAbbreviations = [...ambiguousZones.keys()].join("|");

export function ambiguousZoneWarning(zone) {
  const abbreviation = typeof zone === "string" ? zone.trim().toUpperCase() : "";
  const meanings = ambiguousZones.get(abbreviation);
  return meanings === undefined ? null : `${abbreviation} is ambiguous${meanings}`;
}

const zoneAliases = new Map(Object.entries({
  "pacific time": "pt", "eastern time": "et", z: "utc", gmt: "utc",
  "pacific standard time": "utc-8:00", pst: "utc-8:00",
  "pacific daylight time": "utc-7:00", pdt: "utc-7:00",
  "eastern standard time": "utc-5:00", est: "utc-5:00",
  "eastern daylight time": "utc-4:00", edt: "utc-4:00",
  "japan standard time": "utc+9:00", jst: "utc+9:00",
  "india standard time": "utc+5:30",
  "central european time": "utc+1:00", cet: "utc+1:00", cest: "utc+2:00",
  "anywhere on earth": "utc-12:00", aoe: "utc-12:00",
}));

export function zoneKey(zone) {
  if (typeof zone !== "string" || !zone.trim()) return null;
  zone = zone.trim().toLowerCase();
  const offset = /^(?:utc|gmt)([+-])([0-9]{1,2})(?::([0-9]{2}))?$/.exec(zone);
  if (offset) {
    const hours = Number(offset[2]);
    const minutes = Number(offset[3] ?? 0);
    return hours === 0 && minutes === 0 ? "utc" : `utc${offset[1]}${hours}:${String(minutes).padStart(2, "0")}`;
  }
  return zoneAliases.get(zone) ?? zone;
}

function wallTime(year, month, dayOfMonth, hour, minuteOfHour) {
  const date = new Date(0);
  date.setUTCFullYear(year, month - 1, dayOfMonth);
  date.setUTCHours(hour, minuteOfHour);
  if (date.getUTCFullYear() !== year || date.getUTCMonth() !== month - 1 ||
      date.getUTCDate() !== dayOfMonth || date.getUTCHours() !== hour ||
      date.getUTCMinutes() !== minuteOfHour) return null;
  return date.getTime();
}

function representedTime(formatter, timestamp) {
  const parts = formatter.formatToParts(timestamp);
  const part = (name) => Number(parts.find(({ type }) => type === name)?.value);
  return wallTime(part("year"), part("month"), part("day"), part("hour"), part("minute"));
}

function regionalInstant(wall, zone) {
  let formatter;
  try {
    formatter = new Intl.DateTimeFormat("en-GB", {
      timeZone: zone, year: "numeric", month: "numeric", day: "numeric",
      hour: "numeric", minute: "numeric", hourCycle: "h23",
    });
  } catch {
    return null;
  }

  // Sample on both sides of a possible daylight-saving transition.
  const offsets = new Set([-2 * day, 0, 2 * day].map((delta) => {
    const instant = wall + delta;
    return representedTime(formatter, instant) - instant;
  }));
  const matches = [...offsets].map((offset) => wall - offset)
    .filter((instant) => representedTime(formatter, instant) === wall);
  // A clock reading in a gap or repeated hour is not a unique instant.
  return matches.length === 1 ? matches[0] : null;
}

export function deadlineInstant({ date, time, timezone }) {
  const dateParts = typeof date === "string" && /^([0-9]{4})-([0-9]{2})-([0-9]{2})$/.exec(date);
  const timeParts = typeof time === "string" && /^([0-9]{2}):([0-9]{2})$/.exec(time);
  if (!dateParts || !timeParts) return null;
  const wall = wallTime(...dateParts.slice(1).map(Number), ...timeParts.slice(1).map(Number));
  const zone = zoneKey(timezone);
  if (wall === null || !zone || ambiguousZones.has(zone.toUpperCase())) return null;
  if (zone === "utc") return wall;
  const fixed = /^utc([+-])([0-9]{1,2}):([0-9]{2})$/.exec(zone);
  if (fixed) {
    const [, sign, hour, min] = fixed;
    if (Number(hour) > 23 || Number(min) > 59) return null;
    const minutes = Number(hour) * 60 + Number(min);
    return wall - (sign === "-" ? -minutes : minutes) * minute;
  }
  const regional = regionalZones.get(zone) ?? (zone.includes("/") ? zone : null);
  return regional ? regionalInstant(wall, regional) : null;
}

export function localTime(deadline, timeZone = Intl.DateTimeFormat().resolvedOptions().timeZone) {
  const instant = deadlineInstant(deadline);
  if (instant === null) return null;
  return new Intl.DateTimeFormat("en-GB", {
    timeZone, dateStyle: "full", timeStyle: "short", hourCycle: "h23",
  }).format(instant);
}
