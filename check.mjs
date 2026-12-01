import { extract } from "./rules.mjs";

export const sections = ["deadlines", "eligibility", "deliverables", "conflicts"];

export function hasQuote(text, quote) {
  return typeof quote === "string" && quote.trim() !== "" && text.includes(quote);
}

export function verify(raw, text) {
  const verified = { dropped: 0 };
  for (const section of sections) {
    const items = Array.isArray(raw[section]) ? raw[section] : [];
    const fields = section === "conflicts" ? ["quote_a", "quote_b"] : ["quote"];
    verified[section] = items.filter((item) => item && typeof item === "object" &&
      fields.every((field) => hasQuote(text, item[field])));
    verified.dropped += items.length - verified[section].length;
  }
  return verified;
}

export function check(text) {
  if (typeof text !== "string") throw new TypeError("Pass the notice text as a string.");
  return verify(extract(text), text);
}
