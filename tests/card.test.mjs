// Futtatás: node --test tests/card.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

let Card;
globalThis.window = {};
globalThis.HTMLElement = class { attachShadow() { return (this.shadowRoot = { innerHTML: "", querySelectorAll: () => [], querySelector: () => null }); } };
globalThis.customElements = { get: () => Card, define: (_, c) => { Card = c; } };
(0, eval)(readFileSync(new URL("../custom_components/egeszsegpenztar_hu/frontend/egeszsegpenztar-card.js", import.meta.url), "utf8"));

const hass = (...ids) => {
  const h = { entities: {}, states: {}, devices: {} };
  for (const [d, osszeg] of ids) {
    h.devices[d] = { name: "Pénztár", name_by_user: `Tag <${d}>` };
    for (const [k, state] of [["balance", osszeg], ["last_reading", "2026-12-29T08:00:00Z"], ["refresh", "unknown"]]) {
      const entity_id = `x.${d}_${k}`;
      h.entities[entity_id] = { platform: "egeszsegpenztar_hu", translation_key: k, entity_id, device_id: d };
      h.states[entity_id] = { state, attributes: { ok: true } };
    }
  }
  return h;
};
const rajz = (config, h) => { const c = new Card(); c.setConfig(config); c.hass = h; return c.shadowRoot.innerHTML; };
const db = (s) => s.split("<ha-card>").length - 1;

test("két tagság két kártya", () => {
  const s = rajz({}, hass(["a", "1000"], ["b", "2000"]));
  assert.equal(db(s), 2);
  assert.equal(s.split("</ha-card>").length - 1, 2);
  assert.match(s, /1\u00a0000\u00a0Ft/); assert.match(s, /2\u00a0000\u00a0Ft/);
  assert.match(s, /Tag &#60;a&#62;/);
});
test("device_id csak egyet mutat", () => {
  const s = rajz({ device_id: "b" }, hass(["a", "1000"], ["b", "2000"]));
  assert.equal(db(s), 1); assert.match(s, /2\u00a0000/); assert.doesNotMatch(s, /1\u00a0000/);
});
test("tagság nélkül és rossz device_id-vel", () => {
  assert.match(rajz({}, hass()), /Pénztár hozzáadása/);
  assert.match(rajz({ device_id: "z" }, hass(["a", "1000"])), /nem található/);
});
test("tételek: név, irány, elrejtés", () => {
  const h = hass(["a", "1000"]);
  h.entities.t = { platform: "egeszsegpenztar_hu", translation_key: "last_item", entity_id: "t", device_id: "a" };
  h.states.t = { state: "-300", attributes: { items: [{ date: "2026-12-22", amount: -300, balance: 1000, pending: true, name: "<b>Patika" }, { date: "2026-12-01", amount: 500, balance: 1300, pending: false }] } };
  const s = rajz({}, h);
  assert.match(s, /&#60;b&#62;Patika/); assert.match(s, /zárolva/); assert.match(s, /Jóváírás<\/b>/); assert.match(s, /maradt 1\u00a0300/);
  assert.doesNotMatch(rajz({ items: 0 }, h), /Utolsó tételek/);
  assert.doesNotMatch(rajz({ items: 1 }, h), /maradt 1\u00a0300/);
});
test("kódmező csak kézi módban", () => {
  const h = hass(["a", "1000"]); assert.doesNotMatch(rajz({}, h), /<form/);
  h.entities.c = { platform: "egeszsegpenztar_hu", translation_key: "code", entity_id: "text.c", device_id: "a" }; h.states.c = { state: "unknown", attributes: {} };
  assert.match(rajz({}, h), /data-c="text&#46;c"|data-c="text\.c"/);
});
