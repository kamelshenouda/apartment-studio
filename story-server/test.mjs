// Checks the story server's request handling without calling the model.
import assert from "node:assert/strict";
import handler, { facts, write, SYSTEM, MODEL } from "./api/story.js";

const lines = [["Warm minimal", "Oak, linen and lime plaster."], ["The sun", "New Cairo, at every hour of the year"],
  ["Living room", "36.3 m², the sofa faces the garden"]];
assert.ok(facts({ lines }).includes("Living room: 36.3 m²"));
assert.equal(facts({ lines: [] }), null);
assert.equal(facts({ lines: "x" }), null);
assert.equal(facts({ lines: Array(25).fill(["a", "b"]) }), null);
assert.equal(facts({ lines: [[1, 2]] }), null);

let sent = null;
const fake = { messages: { create: async (p) => { sent = p; return { stop_reason: "end_turn", content: [{ type: "text", text: " A story. " }] }; } } };
assert.equal(await write("facts", fake), "A story.");
assert.equal(sent.model, MODEL); assert.equal(sent.system, SYSTEM); assert.ok(sent.max_tokens <= 400);
const refuse = { messages: { create: async () => ({ stop_reason: "refusal", content: [] }) } };
assert.equal(await write("facts", refuse), "");

function call(method, origin, body) {
  return new Promise((done) => {
    const res = { h: {}, code: 0, setHeader(k, v) { this.h[k] = v; }, status(c) { this.code = c; return this; },
      json(o) { done({ code: this.code, body: o, h: this.h }); }, end() { done({ code: this.code, h: this.h }); } };
    handler({ method, headers: { origin, "x-forwarded-for": "1.2.3.4" }, body }, res);
  });
}
let r = await call("OPTIONS", "https://apartment.kamelnabil.com");
assert.equal(r.code, 204); assert.equal(r.h["Access-Control-Allow-Origin"], "https://apartment.kamelnabil.com");
r = await call("POST", "https://evil.example", { lines });
assert.equal(r.code, 403); assert.equal(r.h["Access-Control-Allow-Origin"], undefined);
r = await call("GET", "https://apartment.kamelnabil.com");
assert.equal(r.code, 405);
r = await call("POST", "https://apartment.kamelnabil.com", { lines: [] });
assert.equal(r.code, 400);
r = await call("POST", "https://apartment.kamelnabil.com", "not json");
assert.equal(r.code, 400);
console.log("story server: all checks pass");
