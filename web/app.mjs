import { check, hasQuote } from "./check.mjs";
import { checkWithAI } from "./anthropic.mjs";
import { conditionFromQuote, deadlineValue } from "./rules.mjs";
import { ambiguousZoneWarning, localTime, zoneKey } from "./time.mjs";

window.noticecheck = Object.freeze({ check });

const get = (id) => document.getElementById(id);
const notice = get("notice");
const key = get("api-key");
const status = get("status");
const results = get("results");
const form = get("notice-form");
const editor = get("notice-editor");
const checkButton = get("check-button");
const timeZone = Intl.DateTimeFormat().resolvedOptions().timeZone;
const keyName = "noticecheck.anthropic-key";
const example = notice.defaultValue;
let pending = null;

function readKey() {
  try {
    return sessionStorage.getItem(keyName) ?? "";
  } catch {
    return "";
  }
}

function storeKey(value) {
  try {
    if (value) sessionStorage.setItem(keyName, value);
    else sessionStorage.removeItem(keyName);
    get("key-hint").textContent = "Your key is stored only for this tab's session.";
  } catch {
    get("key-hint").textContent = "This browser cannot store your key for this tab's session.";
  }
}

key.value = readKey();

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text != null) node.textContent = text;
  if (className) node.className = className;
  return node;
}

const studentLabels = new Map([
  ["undergrad_only", "Undergraduates only"],
  ["enrolled_degree", "Enrolled in a degree program"],
  ["students_or_recent_grads", "Current students or recent graduates"],
  ["no_requirement", "No student status required"],
]);
const statusLabels = new Map([["required", "Required"], ["optional", "Optional"], ["conditional", "Conditional"]]);

function eligibilityTitle(item) {
  switch (item.category) {
    case "age": {
      const { age_min: min, age_max: max } = item;
      if (Number.isInteger(min) && Number.isInteger(max)) return `Ages ${min}–${max}`;
      if (Number.isInteger(min)) return `Age ${min} or older`;
      if (Number.isInteger(max)) return `Age ${max} or younger`;
      return "Age";
    }
    case "student_status": return studentLabels.get(item.value) ?? "Student status";
    case "country": {
      const countries = Array.isArray(item.countries) ? item.countries.filter((name) => typeof name === "string").join(", ") : "";
      if (item.mode === "worldwide") return "All countries and regions";
      if (countries && item.mode === "only") return `Only ${countries}`;
      if (countries && item.mode === "except") return `Except ${countries}`;
      return "Countries and regions";
    }
    case "exception": return "Exception";
    default: return "Eligibility";
  }
}

function deadlineOriginal(item) {
  if (hasQuote(item.quote, item.original)) return item.original;
  const parsed = deadlineValue(item.quote);
  if (parsed && parsed.date === item.date && parsed.time === item.time && zoneKey(parsed.timezone) === zoneKey(item.timezone)) {
    return parsed.original;
  }
  return item.quote;
}

function blockquote(text) {
  const quote = element("blockquote", text, "quote");
  quote.dir = "auto";
  return quote;
}

function labeledQuote(text) {
  const source = element("div");
  source.append(element("span", "Source quote", "quote-label"), blockquote(text));
  return source;
}

function renderRows(id, items, label, titleFor, badgeFor = () => label) {
  const body = get(id);
  body.replaceChildren();
  if (!items.length) {
    const row = body.insertRow();
    const empty = row.insertCell();
    empty.colSpan = 3;
    empty.className = "empty";
    empty.textContent = `${label} — no items with verified quotes.`;
    return;
  }
  for (const item of items) {
    const row = body.insertRow();
    const done = element("label", null, "done-box");
    const box = element("input");
    const title = element("strong", titleFor(item), "item-title");
    box.type = "checkbox";
    box.setAttribute("aria-label", `Done (${label}) ${title.textContent}`);
    done.append(box);
    row.insertCell().append(done);
    const content = row.insertCell();
    content.append(element("span", badgeFor(item), "badge"), title);
    row.insertCell().append(blockquote(item.quote));
  }
}

function deliverableBadge(item) {
  if (item.status !== "conditional") return statusLabels.get(item.status) ?? "Submission";
  const condition = hasQuote(item.quote, item.condition) ? item.condition : conditionFromQuote(item.quote);
  return condition ? `Conditional · ${condition}` : `Conditional · ${item.quote}`;
}

function deliverableTitle(item) {
  const title = typeof item.item === "string" && item.item.trim() || "Submission";
  return title.replace(/^./u, (first) => first.toUpperCase());
}

function renderDeadlines(deadlines, conflicts) {
  const list = get("local-deadlines");
  list.replaceChildren();
  get("user-zone").textContent = timeZone;
  const deadlineConflicts = conflicts.filter((item) => item.topic === "deadline");
  get("deadline-warning").hidden = deadlineConflicts.length === 0;

  const values = [...deadlines];
  for (const conflict of deadlineConflicts) {
    for (const quote of [conflict.quote_a, conflict.quote_b]) {
      if (values.some((item) => hasQuote(item.quote, quote) || hasQuote(quote, item.quote))) continue;
      values.push({ ...deadlineValue(quote), quote });
    }
  }
  const seen = new Set();
  for (const item of values) {
    const signature = JSON.stringify(item.date ? [item.date, item.time, zoneKey(item.timezone)] : [item.quote]);
    if (seen.has(signature)) continue;
    seen.add(signature);
    const card = element("li");
    const source = element("p", null, "original");
    const original = element("q", deadlineOriginal(item));
    original.dir = "auto";
    source.append("As written ", original);
    const displayTime = ambiguousZoneWarning(item.timezone) ?? localTime(item, timeZone) ??
      "Check the time and time zone in the notice";
    card.append(element("strong", displayTime, "local-value"), source);
    list.append(card);
  }
  if (!list.children.length) list.append(element("li", "No deadlines with verified quotes.", "empty"));
}

function renderConflicts(conflicts) {
  const disclosure = get("conflicts");
  disclosure.hidden = conflicts.length === 0;
  disclosure.open = false;
  const list = get("conflict-quotes");
  list.replaceChildren();
  for (const item of conflicts) {
    const entry = element("li");
    const label = item.topic === "deadline" ? "Conflicting deadlines" : "Conflicting statements";
    entry.append(element("strong", label), labeledQuote(item.quote_a), labeledQuote(item.quote_b));
    list.append(entry);
  }
}

function render(result) {
  renderDeadlines(result.deadlines, result.conflicts);
  renderRows("deadline-rows", result.deadlines, "Deadline", deadlineOriginal);
  renderRows("eligibility-rows", result.eligibility, "Eligibility", eligibilityTitle);
  renderRows("deliverable-rows", result.deliverables, "Submission", deliverableTitle, deliverableBadge);
  renderConflicts(result.conflicts);
  get("dropped").textContent = `Items not shown because the quote was not found in the notice: ${result.dropped}`;
  editor.open = false;
  results.hidden = false;
  results.focus({ preventScroll: true });
  const bounds = results.getBoundingClientRect();
  if (bounds.top < 0 || bounds.bottom > window.innerHeight) results.scrollIntoView();
}

function resetResults() {
  pending?.abort();
  pending = null;
  checkButton.disabled = false;
  form.removeAttribute("aria-busy");
  status.textContent = "";
  results.hidden = true;
}

function syncMode() {
  const ai = form.elements.mode.value === "ai";
  get("key-panel").hidden = !ai;
  get("ai-privacy").hidden = !ai;
  get("rules-privacy").hidden = ai;
  key.required = ai;
}

form.addEventListener("change", (event) => {
  if (event.target.name === "mode") {
    resetResults();
    syncMode();
  }
});
syncMode();

for (const link of document.querySelectorAll('a[href="#notice"]')) {
  link.addEventListener("click", () => { editor.open = true; });
}
notice.addEventListener("input", resetResults);
get("restore-example").addEventListener("click", () => {
  resetResults();
  notice.value = example;
  notice.focus();
});
key.addEventListener("input", () => {
  resetResults();
  storeKey(key.value);
});
get("clear-key").addEventListener("click", () => {
  resetResults();
  key.value = "";
  storeKey("");
  key.focus();
});

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const text = notice.value;
  resetResults();
  if (!text.trim()) {
    status.textContent = "Paste the notice text.";
    notice.focus();
    return;
  }
  if (form.elements.mode.value === "rules") {
    render(check(text));
    return;
  }
  const controller = new AbortController();
  pending = controller;
  checkButton.disabled = true;
  form.setAttribute("aria-busy", "true");
  status.textContent = "Waiting for Anthropic…";
  try {
    const result = await checkWithAI(text, key.value, { signal: controller.signal });
    if (controller === pending) {
      status.textContent = "";
      render(result);
    }
  } catch (error) {
    if (controller === pending) {
      if (error instanceof TypeError) {
        status.textContent = "Could not connect to Anthropic. Check your connection.";
      } else if (error instanceof SyntaxError) {
        status.textContent = "Could not read the AI reply as JSON.";
      } else {
        status.textContent = error.message;
      }
    }
  } finally {
    if (controller === pending) {
      pending = null;
      checkButton.disabled = false;
      form.removeAttribute("aria-busy");
    }
  }
});
