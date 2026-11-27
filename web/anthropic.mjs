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
    if (start < 0 || end < start) throw new Error("AI の回答を JSON として読めませんでした。");
    parsed = JSON.parse(body.slice(start, end + 1));
  }
  const entries = Array.isArray(parsed) ? parsed : parsed?.notices;
  const result = entries?.[0];
  if (!Array.isArray(entries) || entries.length !== 1 || result?.id !== noticeId ||
      !sections.every((section) => Array.isArray(result[section]))) {
    throw new Error("AI の回答に確かめ表の形式が見つかりませんでした。");
  }
  return result;
}

export async function checkWithAI(text, key, { signal, request = fetch } = {}) {
  if (!key?.trim()) throw new Error("Anthropic の API キーを入力してください。");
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
      throw new Error("Anthropic の API キーとモデルへのアクセスを確認してください。");
    }
    throw new Error(`Anthropic がエラーを返しました（HTTP ${response.status}）。`);
  }
  const reply = await response.json();
  if (reply.stop_reason === "max_tokens") throw new Error("AI の回答が途中で切れました。");
  const answer = reply.content?.filter((part) => part.type === "text").map((part) => part.text).join("\n");
  if (!answer) throw new Error("AI から読み取れる回答がありませんでした。");
  return verify(parseChecklist(answer), text);
}
