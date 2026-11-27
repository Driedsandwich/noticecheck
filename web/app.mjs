import { check, hasQuote } from "./check.mjs";
import { checkWithAI } from "./anthropic.mjs";
import { conditionFromQuote, deadlineValue } from "./rules.mjs";
import { localTime, zoneKey } from "./time.mjs";

window.noticecheck = Object.freeze({ check });

const get = (id) => document.getElementById(id);
const notice = get("notice");
const key = get("api-key");
const status = get("status");
const results = get("results");
const form = get("notice-form");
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
    get("key-hint").textContent = "キーはこのタブのセッションにだけ保存します。";
  } catch {
    get("key-hint").textContent = "このブラウザではキーをセッションに保存できません。";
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
  ["undergrad_only", "学部生のみ"],
  ["enrolled_degree", "学位課程に在籍"],
  ["students_or_recent_grads", "在学生・最近の卒業生"],
  ["no_requirement", "学生である必要なし"],
]);
const statusLabels = new Map([["required", "必須"], ["optional", "任意"], ["conditional", "条件つき"]]);

function eligibilityTitle(item) {
  switch (item.category) {
    case "age": {
      const { age_min: min, age_max: max } = item;
      if (Number.isInteger(min) && Number.isInteger(max)) return `${min}〜${max} 歳`;
      if (Number.isInteger(min)) return `${min} 歳以上`;
      if (Number.isInteger(max)) return `${max} 歳以下`;
      return "年齢";
    }
    case "student_status": return studentLabels.get(item.value) ?? "学生の資格";
    case "country": {
      const countries = Array.isArray(item.countries) ? item.countries.filter((name) => typeof name === "string").join("、") : "";
      if (item.mode === "worldwide") return "すべての国・地域";
      if (countries && item.mode === "only") return `${countries} のみ`;
      if (countries && item.mode === "except") return `${countries} を除く`;
      return "国・地域";
    }
    case "exception": return "例外";
    default: return "応募資格";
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

function renderRows(id, items, label, titleFor, badgeFor = () => null) {
  const body = get(id);
  body.replaceChildren();
  if (!items.length) {
    const row = body.insertRow();
    const empty = row.insertCell();
    empty.colSpan = 2;
    empty.className = "empty";
    empty.textContent = "引用で確認できた項目はありません。";
    return;
  }
  for (const item of items) {
    const row = body.insertRow();
    const box = element("input");
    const title = element("strong", titleFor(item), "item-title");
    box.type = "checkbox";
    box.setAttribute("aria-label", `済み（${label}） ${title.textContent}`);
    row.insertCell().append(box);
    const content = row.insertCell();
    content.append(title);
    const badge = badgeFor(item);
    if (badge) content.append(element("span", badge, "badge"));
    content.append(blockquote(item.quote));
  }
}

function deliverableBadge(item) {
  if (item.status !== "conditional") return statusLabels.get(item.status) ?? null;
  const condition = hasQuote(item.quote, item.condition) ? item.condition : conditionFromQuote(item.quote);
  return condition ? `条件つき · ${condition}` : `条件つき · ${item.quote}`;
}

function renderDeadlines(deadlines, conflicts) {
  const list = get("local-deadlines");
  list.replaceChildren();
  get("user-zone").textContent = timeZone;
  const deadlineConflicts = conflicts.filter((item) => item.topic === "deadline");
  get("deadline-warning").hidden = deadlineConflicts.length === 0;
  get("deadline-policy").hidden = deadlineConflicts.length === 0;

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
    source.append("案内の表記 ", original);
    card.append(element("strong", localTime(item, timeZone) ?? "原文で時刻・時間帯を確認", "local-value"), source);
    list.append(card);
  }
  if (!list.children.length) list.append(element("li", "引用で確認できた締切はありません。", "empty"));
}

function renderConflicts(conflicts) {
  get("conflicts").hidden = conflicts.length === 0;
  const list = get("conflict-quotes");
  list.replaceChildren();
  for (const item of conflicts) {
    const entry = element("li");
    const label = item.topic === "deadline" ? "締切の食い違い" : "記述の食い違い";
    entry.append(element("strong", label), blockquote(item.quote_a), blockquote(item.quote_b));
    list.append(entry);
  }
}

function render(result) {
  renderDeadlines(result.deadlines, result.conflicts);
  renderRows("deadline-rows", result.deadlines, "締切", deadlineOriginal);
  renderRows("eligibility-rows", result.eligibility, "資格", eligibilityTitle);
  renderRows("deliverable-rows", result.deliverables, "提出物",
    (item) => typeof item.item === "string" && item.item.trim() ? item.item : "提出物", deliverableBadge);
  renderConflicts(result.conflicts);
  get("dropped").textContent = `引用を確認できず除外した項目 ${result.dropped} 件`;
  results.hidden = false;
  results.focus();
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
    status.textContent = "案内の文を貼ってください。";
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
  status.textContent = "Anthropic の回答を待っています。";
  try {
    const result = await checkWithAI(text, key.value, { signal: controller.signal });
    if (controller === pending) {
      status.textContent = "";
      render(result);
    }
  } catch (error) {
    if (controller === pending) {
      status.textContent = error instanceof TypeError
        ? "Anthropic に接続できませんでした。通信状況を確認してください。"
        : error.message;
    }
  } finally {
    if (controller === pending) {
      pending = null;
      checkButton.disabled = false;
      form.removeAttribute("aria-busy");
    }
  }
});
