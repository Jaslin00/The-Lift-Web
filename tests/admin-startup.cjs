// Run with node --test tests/admin-startup.cjs
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

test("the shipped scripts start the admin trip monitor in one browser scope", async () => {
  const web = path.join(__dirname, "..", "web");
  const html = fs.readFileSync(path.join(web, "index.html"), "utf8");
  const elements = new Map();
  function element(key) {
    if (!elements.has(key)) elements.set(key, {});
    return elements.get(key);
  }
  const context = vm.createContext({
    document: {
      getElementById: element, querySelector: element,
      querySelectorAll: () => [], addEventListener() {}
    },
    location: new URL("http://localhost/operations#home"),
    URLSearchParams, window: { addEventListener() {} }, setInterval() {},
    async fetch(url, options) {
      assert.equal(url, "/api/state");
      assert.equal(options.headers["X-FairTaxi-Portal"], "admin");
      return { ok: true, json: async () => ({ role: "admin", name: "Desk", offers: [] }) };
    }
  });
  for (const [, src] of html.matchAll(/<script\b[^>]*\bsrc="([^"]+)"/g)) {
    const file = path.join(web, new URL(src, "http://localhost").pathname);
    vm.runInContext(fs.readFileSync(file, "utf8"), context, { filename: file });
  }
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(element("notice").textContent, "");
  assert.match(element("page").innerHTML, /Trip monitor/);
  assert.match(element("page").innerHTML, /Ongoing/);
});
