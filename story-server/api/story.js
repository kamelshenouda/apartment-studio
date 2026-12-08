// The Apartment Studio's design story: a short paragraph from Claude Haiku, written from the
// rules-based summary the studio already shows. Only that summary is sent, never the drawing.
// Settings (Vercel environment variables):
//   ANTHROPIC_API_KEY  the key (keep it in a workspace with a monthly spend limit in the Claude Console)
//   ALLOWED_ORIGINS    comma-separated pages that may ask (default: the studio's own address)
//   DAILY_CAP          stories per day, per running server (default 300)
//   PER_IP_HOUR        stories per visitor per hour (default 6)
import Anthropic from "@anthropic-ai/sdk";

export const MODEL = "claude-haiku-5-5";
const ORIGINS = (process.env.ALLOWED_ORIGINS || "https://apartment.kamelnabil.com")
  .split(",").map((s) => s.trim()).filter(Boolean);
const DAILY_CAP = +process.env.DAILY_CAP || 300;
const PER_IP_HOUR = +process.env.PER_IP_HOUR || 6;

export const SYSTEM = `You are the interior designer of the Apartment Studio. You write the short design story that opens a homeowner's home page.

You get the facts the studio worked out: the style, the layout, the sun, and each room's use with its reason. Write one paragraph of 70 to 110 words, warm and plain, in the second person ("your"), as a designer explaining choices to the owner.

- Use only the facts given. Never invent a size, a material, a colour, a view or a person.
- Keep any number exactly as given.
- No names of people, even if a room name contains one.
- No headings, no lists, no quotation marks around the paragraph, no sign-off.`;

let day = "", used = 0;
const hits = new Map();

function allowed(origin) {
  return ORIGINS.includes(origin);
}

function limited(ip) {
  const today = new Date().toISOString().slice(0, 10);
  if (today !== day) { day = today; used = 0; hits.clear(); }
  if (used >= DAILY_CAP) return "The studio has written all its stories for today. Try again tomorrow.";
  const now = Date.now(), mine = (hits.get(ip) || []).filter((t) => now - t < 3600e3);
  if (mine.length >= PER_IP_HOUR) return "That's enough stories for this hour. Try again later.";
  mine.push(now); hits.set(ip, mine); used++;
  return "";
}

// The studio's summary: up to 24 [label, text] lines, plain text, a few thousand characters at most.
export function facts(body) {
  const lines = body && Array.isArray(body.lines) ? body.lines : null;
  if (!lines || !lines.length || lines.length > 24) return null;
  const out = [];
  for (const l of lines) {
    if (!Array.isArray(l) || l.length !== 2 || typeof l[0] !== "string" || typeof l[1] !== "string") return null;
    const a = l[0].replace(/\s+/g, " ").trim().slice(0, 60), b = l[1].replace(/\s+/g, " ").trim().slice(0, 400);
    if (b) out.push(a ? `${a}: ${b}` : b);
  }
  const text = out.join("\n");
  return text && text.length <= 5000 ? text : null;
}

export async function write(text, client = new Anthropic()) {
  const r = await client.messages.create({
    model: MODEL,
    max_tokens: 400,
    thinking: { type: "disabled" },
    output_config: { effort: "low" },
    system: SYSTEM,
    messages: [{ role: "user", content: `The facts:\n${text}` }],
  });
  if (r.stop_reason === "refusal") return "";
  return r.content.filter((b) => b.type === "text").map((b) => b.text).join("").trim();
}

export default async function handler(req, res) {
  const origin = req.headers.origin || "";
  if (allowed(origin)) {
    res.setHeader("Access-Control-Allow-Origin", origin);
    res.setHeader("Vary", "Origin");
    res.setHeader("Access-Control-Allow-Methods", "POST, OPTIONS");
    res.setHeader("Access-Control-Allow-Headers", "Content-Type");
  }
  if (req.method === "OPTIONS") return res.status(allowed(origin) ? 204 : 403).end();
  if (req.method !== "POST") return res.status(405).json({ error: "POST only" });
  if (!allowed(origin)) return res.status(403).json({ error: "This page may not ask for a story." });
  let body = req.body;
  if (typeof body === "string") { try { body = JSON.parse(body); } catch { body = null; } }
  const text = facts(body);
  if (!text) return res.status(400).json({ error: "The summary was missing or too long." });
  const ip = String(req.headers["x-forwarded-for"] || "").split(",")[0].trim() || "?";
  const why = limited(ip);
  if (why) return res.status(429).json({ error: why });
  try {
    const story = await write(text);
    if (!story) return res.status(502).json({ error: "No story this time." });
    return res.status(200).json({ story, model: MODEL });
  } catch (e) {
    console.error("story failed", e && e.status, e && e.message);
    return res.status(502).json({ error: "The story could not be written just now." });
  }
}
