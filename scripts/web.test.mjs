import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { JSDOM } from "jsdom";
import { check, verify } from "../web/check.mjs";
import { checkWithAI, model } from "../web/anthropic.mjs";
import { ambiguousZoneWarning, deadlineInstant, localTime } from "../web/time.mjs";
import { promptTemplate } from "../web/prompt.mjs";

const read = (name) => readFileSync(new URL(name, import.meta.url), "utf8");
const html = read("../web/index.html");
const agentsHtml = read("../web/agents.html");

test("required copy in the HTML", (t) => {
  const checks = [
    ["local privacy", /Runs on your device · Free<\/strong><br>Your notice stays on your device\./],
    ["default reading", /Browser rules \(default\)/],
    ["conflict policy", /Both deadlines appear in the notice\. An update may replace an earlier deadline\. NoticeCheck cannot tell which deadline applies\. Ask the organizer which deadline applies\./],
    ["agent entry", /href="\.\/agents\.html"[^>]*>For AI agents/],
  ];
  const matched = checks.filter(([, pattern]) => pattern.test(html));
  t.diagnostic(`Required HTML copy: ${matched.length}/${checks.length}`);
  assert.deepEqual(matched, checks);
});

test("agent tools and third-party notices are discoverable", () => {
  assert.match(agentsHtml, /noticecheck check notice\.txt/);
  assert.match(agentsHtml, /stdio/);
  assert.match(agentsHtml, /check_notice/);
  assert.match(agentsHtml, /window\.noticecheck\.check\(text\)/);
  for (const page of [html, agentsHtml]) {
    assert.equal([...page.matchAll(/href="\.\/THIRD_PARTY_NOTICES\.txt"/g)].length, 1);
  }
  assert.ok(read("../web/THIRD_PARTY_NOTICES.txt").trim());
});

test("quoted entries and both sides of a conflict must match character for character", () => {
  const text = "One  quote. Another quote.";
  const raw = {
    deadlines: [{ quote: "One  quote." }, { quote: "One quote." }],
    eligibility: [{ quote: "one  quote." }, { quote: " " }],
    deliverables: [null],
    conflicts: [
      { quote_a: "One  quote.", quote_b: "Another quote." },
      { quote_a: "One  quote.", quote_b: "Invented quote." },
    ],
  };
  const checked = verify(raw, text);
  assert.deepEqual(checked.deadlines, [raw.deadlines[0]]);
  assert.deepEqual(checked.eligibility, []);
  assert.deepEqual(checked.deliverables, []);
  assert.deepEqual(checked.conflicts, [raw.conflicts[0]]);
  assert.equal(checked.dropped, 5);
});

test("rules distinguish actual deadlines from announcements and equivalent times", () => {
  const text = [
    "Decisions will be sent on May 3, 2027, after the deadline.",
    "Two weeks after the deadline, results will be sent on May 6, 2027.",
    "The application deadline is April 4, 2027 at noon.",
    "Submit your entry before April 4, 2027, 12:00 JST (equivalent to 03:00 UTC on April 4, 2027).",
    "Update: The deadline is April 4, 2027 at 12:00 IST.",
    "Reminder: Applications still close on April 4, 2027, 12:00 UTC+09:00.",
    "A team roster is required only if you apply as a team.",
    "If you are under 18, you must also submit a parental consent form.",
  ].join("\n");
  const result = check(text);
  assert.deepEqual(result.deadlines.map(({ date, time, timezone }) => [date, time, timezone]), [
    ["2027-04-04", null, null],
    ["2027-04-04", "12:00", "JST"],
    ["2027-04-04", "12:00", "IST"],
    ["2027-04-04", "12:00", "UTC+09:00"],
  ]);
  assert.equal(result.conflicts.length, 2);
  assert.equal(check([
    "The application deadline is April 4, 2027 at 12:00 PT.",
    "The deadline is April 4, 2027 at 19:00 UTC.",
  ].join("\n")).conflicts.length, 0);
  assert.deepEqual(result.deliverables.map(({ condition }) => condition), ["if you apply as a team", "If you are under 18"]);
  assert.equal(result.dropped, 0);
  for (const zone of ["IST", "CST", "BST"]) {
    const ambiguous = check([
      `The deadline is April 4, 2027 at 12:00 ${zone}.`,
      "The deadline is April 4, 2027 at 12:00 GMT+5:30.",
    ].join("\n"));
    assert.equal(ambiguous.deadlines[0].timezone, zone);
    assert.match(ambiguous.deadlines[0].original, new RegExp(`12:00 ${zone}$`));
    assert.equal(ambiguous.conflicts.length, 1);
  }
});

test("team sizes, experience and word counts are not age limits", () => {
  const text = [
    "Teams must have between 2 and 5 members.",
    "Applicants must have at least 2 years of experience.",
    "Submit a personal statement between 300 and 500 words.",
  ].join(" ");
  assert.deepEqual(check(text).eligibility, []);
  const quote = "Teams must have between 2 and 5 members aged 18-25.";
  assert.deepEqual(check(quote).eligibility, [{ category: "age", age_min: 18, age_max: 25, quote }]);
  assert.equal(check("Applicants must be at least 18 years of age.").eligibility[0].age_min, 18);
});

test("Intl handles regional DST, fixed offsets, date changes, and ambiguous or missing times", () => {
  const input = (date, time, timezone) => ({ date, time, timezone });
  const iso = (...args) => new Date(deadlineInstant(input(...args))).toISOString();
  assert.equal(iso("2027-04-04", "12:00", "PT"), "2027-04-04T19:00:00.000Z");
  assert.equal(iso("2027-01-04", "12:00", "PT"), "2027-01-04T20:00:00.000Z");
  assert.equal(iso("2027-04-04", "12:00", "PST"), "2027-04-04T20:00:00.000Z");
  assert.equal(iso("2027-04-04", "12:00", "GMT+5:30"), "2027-04-04T06:30:00.000Z");
  assert.equal(iso("2027-04-04", "12:00", "India Standard Time"), "2027-04-04T06:30:00.000Z");
  for (const abbreviation of ["ist", "CST", "BST"]) {
    assert.equal(deadlineInstant(input("2027-04-04", "12:00", abbreviation)), null);
    assert.match(ambiguousZoneWarning(abbreviation), new RegExp(`^${abbreviation.toUpperCase()} is ambiguous`));
  }
  assert.equal(iso("2027-04-04", "12:00", "Europe/Paris"), "2027-04-04T10:00:00.000Z");
  assert.equal(iso("2027-04-04", "23:59", "AoE"), "2027-04-05T11:59:00.000Z");
  assert.match(localTime(input("2027-04-04", "23:59", "AoE"), "Asia/Tokyo"), /5 April 2027.*20:59/);
  assert.equal(deadlineInstant(input("2027-11-07", "01:30", "ET")), null);
  assert.equal(deadlineInstant(input("2027-03-14", "02:30", "ET")), null);
  assert.equal(deadlineInstant(input("2027-04-04", "12:00", null)), null);
  assert.equal(deadlineInstant(input("2027-02-31", "12:00", "UTC")), null);
});

test("zone edges: zero offsets, the largest minute, and abbreviations without a known meaning", () => {
  for (const zone of ["UTC+0", "UTC+00:00", "GMT-0:00"]) {
    const text = `The deadline is April 4, 2027 (${zone}).\nReminder: The deadline is April 4, 2027 UTC.`;
    assert.deepEqual(check(text).deadlines.map(({ timezone }) => timezone), [zone, "UTC"]);
    assert.equal(check(text).conflicts.length, 0, zone);
  }
  const instant = (timezone) => deadlineInstant({ date: "2027-04-04", time: "12:00", timezone });
  assert.equal(instant("UTC+05:59"), Date.UTC(2027, 3, 4, 6, 1));
  assert.equal(instant("UTC+05:60"), null);
  // Intl accepts some bare names such as MST. The checker must not guess what they mean.
  assert.equal(instant("MST"), null);
});

test("AI requires a key, uses the original prompt, and verifies the simulated reply locally", async () => {
  const originalPrompt = read("../prompt.txt");
  assert.equal(promptTemplate, originalPrompt);
  assert.equal(read("../noticecheck/prompt.txt"), originalPrompt);
  const source = "Applicants must submit a resume.";
  const fakeReply = [{
    id: "notice", deadlines: [], eligibility: [],
    deliverables: [{ item: "resume", quote: source }, { item: "portfolio", quote: "Submit a portfolio." }],
    conflicts: [],
  }];
  let requests = 0;
  const request = async (url, options) => {
    requests++;
    assert.equal(url, "https://api.anthropic.com/v1/messages");
    assert.equal(options.headers["x-api-key"], "test-key");
    assert.equal(options.headers["anthropic-dangerous-direct-browser-access"], "true");
    const payload = JSON.parse(options.body);
    assert.equal(payload.model, model);
    assert.equal(payload.messages[0].content, originalPrompt.replace("{N}", "1") + "\n\n=== NOTICE notice ===\n" + source);
    return { ok: true, json: async () => ({ content: [{ type: "text", text: JSON.stringify(fakeReply) }] }) };
  };
  await assert.rejects(checkWithAI(source, "", { request }), /Enter your Anthropic API key\./);
  assert.equal(requests, 0);
  const result = await checkWithAI(source, "test-key", { request });
  assert.deepEqual(result.deliverables, [fakeReply[0].deliverables[0]]);
  assert.equal(result.dropped, 1);
  assert.equal(requests, 1);
});

test("page starts with an example, then shows verified results and empty Done boxes", async () => {
  const { window } = new JSDOM(html, { url: "https://noticecheck.example/" });
  const { document } = window;
  const get = (id) => document.getElementById(id);
  const form = get("notice-form");
  const notice = get("notice");
  const apiKey = get("api-key");
  let requests = 0;
  const replaceGlobals = {
    window, document, sessionStorage: window.sessionStorage,
    fetch: async () => {
      requests++;
      const reply = [{
        id: "notice", deadlines: [], eligibility: [], deliverables: [{ quote: "missing" }], conflicts: [],
      }];
      return { ok: true, json: async () => ({ content: [{ type: "text", text: JSON.stringify(reply) }] }) };
    },
  };
  const previous = new Map();
  for (const [name, value] of Object.entries(replaceGlobals)) {
    previous.set(name, Object.getOwnPropertyDescriptor(globalThis, name));
    Object.defineProperty(globalThis, name, { value, configurable: true });
  }
  const fire = (node, type) => node.dispatchEvent(new window.Event(type, { bubbles: true, cancelable: true }));
  try {
    await import("../web/app.mjs");
    assert.equal(get("results").hidden, true);
    assert.equal(get("notice-editor").open, true);
    assert.equal(document.querySelectorAll("tbody tr").length, 0);
    assert.equal(get("rules-privacy").hidden, false);
    assert.equal(get("ai-privacy").hidden, true);
    assert.match(notice.value, /Community Data Hackathon/);
    assert.deepEqual(window.noticecheck.check(notice.value), check(notice.value));
    fire(form, "submit");
    assert.equal(requests, 0);
    assert.equal(get("results").hidden, false);
    assert.equal(document.activeElement, get("results"));
    assert.equal(get("notice-editor").open, false);
    assert.equal(get("deadline-warning").hidden, false);
    assert.equal(get("results").firstElementChild, get("deadline-warning"));
    assert.equal(get("local-deadlines").children.length, 2);
    assert.match(get("local-deadlines").textContent, /12:00 JST.*12:00 IST/);
    assert.equal(get("local-deadlines").lastElementChild.querySelector(".local-value").textContent,
      "IST is ambiguous (India / Ireland / Israel)");
    assert.equal(get("dropped").textContent, "Items not shown because the quote was not found in the notice: 0");
    assert.equal(get("results").querySelectorAll("table").length, 1);
    assert.equal(get("checklists").querySelector("thead .quote-label").textContent, "Source quote");
    assert.equal(get("deadline-rows").querySelector(".badge").textContent, "Deadline");
    assert.match(get("results").textContent, /Done boxes start unchecked and are not saved\./);
    assert.match(get("deliverable-rows").textContent, /Conditional · if you apply as a team/);
    assert.match(get("deliverable-rows").textContent, /Personal statement/);
    const boxes = [...document.querySelectorAll("tbody input[type=checkbox]")];
    assert.ok(boxes.length > 0);
    assert.ok(boxes.every((box) => !box.checked && box.getAttribute("aria-label")?.startsWith("Done")));
    boxes[0].click();
    assert.equal(boxes[0].checked, true);
    assert.equal(boxes[1].checked, false);

    get("results").querySelector('a[href="#notice"]').click();
    assert.equal(get("notice-editor").open, true);
    fire(form, "submit");
    assert.equal(get("checklists").querySelector("input[type=checkbox]").checked, false);
    get("notice-editor").querySelector("summary").click();
    const ai = form.querySelector('[value="ai"]');
    ai.click();
    assert.equal(get("results").hidden, true);
    assert.equal(get("rules-privacy").hidden, true);
    assert.equal(get("ai-privacy").hidden, false);
    assert.match(get("ai-privacy").textContent,
      /When you select Check, the full notice goes to Anthropic using your own API key\. API charges may apply\./);
    assert.equal(apiKey.required, true);
    assert.equal(requests, 0);
    apiKey.value = "test-key";
    fire(apiKey, "input");
    assert.equal(window.sessionStorage.getItem("noticecheck.anthropic-key"), "test-key");
    assert.equal(window.localStorage.length, 0);
    fire(form, "submit");
    await new Promise((resolve) => setImmediate(resolve));
    assert.equal(requests, 1);
    assert.equal(get("results").hidden, false);
    assert.equal(get("dropped").textContent, "Items not shown because the quote was not found in the notice: 1");
    get("clear-key").click();
    assert.equal(window.sessionStorage.length, 0);
    assert.equal(get("results").hidden, true);
  } finally {
    for (const [name, descriptor] of previous) {
      if (descriptor) Object.defineProperty(globalThis, name, descriptor);
      else delete globalThis[name];
    }
    window.close();
  }
});
