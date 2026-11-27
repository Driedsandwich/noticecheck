import { sections, verify } from "./check.mjs";
import { promptTemplate } from "./prompt.mjs";

// The same model name recorded in strong_results.md for the Haiku run.
export const model = "claude-haiku-5-5";
const noticeId = "notice";

export function parseChecklist(text) {
  const body = text.trim().replace(/^```(?:json)?\s*|\s*```$/gi, "");
  let parsed;
  try {
    parsed = JSON.parse(body);
  } catch {
    const start = body.indexOf("[");
    const end = body.lastIndexOf("]");
    if (start < 0 || end < start) throw new Error("Could not read the AI reply as JSON.");
    parsed = JSON.parse(body.slice(start, end + 1));
  }
  const entries = Array.isArray(parsed) ? parsed : parsed?.notices;
  const result = entries?.[0];
  if (!Array.isArray(entries) || entries.length !== 1 || result?.id !== noticeId ||
      !sections.every((section) => Array.isArray(result[section]))) {
    throw new Error("The AI reply did not contain a valid checklist.");
  }
  return result;
}

export async function checkWithAI(text, key, { signal, request = fetch } = {}) {
  if (!key?.trim()) throw new Error("Enter your Anthropic API key.");
  const prompt = promptTemplate.replace("{N}", "1") + "\n\n=== NOTICE " + noticeId + " ===\n" + text;
  const response = await request("https://api.anthropic.com/v1/messages", {
    method: "POST",
    credentials: "omit",
    referrerPolicy: "no-referrer",
    signal,
    headers: {
      "content-type": "application/json",
      "x-api-key": key.trim(),
      "anthropic-version": "2023-06-01",
      "anthropic-dangerous-direct-browser-access": "true",
    },
    body: JSON.stringify({ model, max_tokens: 4096, messages: [{ role: "user", content: prompt }] }),
  });
  if (!response.ok) {
    if (response.status === 401 || response.status === 403) {
      throw new Error("Check your Anthropic API key and model access.");
    }
    throw new Error(`Anthropic returned an error (HTTP ${response.status}).`);
  }
  const reply = await response.json();
  if (reply.stop_reason === "max_tokens") throw new Error("The AI reply was cut off.");
  const answer = reply.content?.filter((part) => part.type === "text").map((part) => part.text).join("\n");
  if (!answer) throw new Error("The AI did not return a readable reply.");
  return verify(parseChecklist(answer), text);
}
