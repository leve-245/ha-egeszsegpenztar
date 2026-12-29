/* Egészségpénztár egyenleg – az egeszsegpenztar_hu integrációhoz
 * type: custom:egeszsegpenztar-card      # magától megtalál minden tagságot
 * items: 5                               # nem kötelező: ennyi tétel látszik, 0: egy sem
 * device_id: ...                         # nem kötelező: csak ez az egy tagság
 */
const GE_D = "egeszsegpenztar_hu";
const geEsc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const geFt = (v, jel) => { const n = Number(v); if (v === undefined || v === null || v === "" || !Number.isFinite(n)) return "–"; const a = Math.round(Math.abs(n)).toString().replace(/\B(?=(\d{3})+$)/g, "\u00a0"); return `${n < 0 ? "−" : jel && n > 0 ? "+" : ""}${a}\u00a0Ft`; };
class EgeszsegpenztarCard extends HTMLElement {
  static getStubConfig() { return {}; }
  static getConfigForm() { return { schema: [{ name: "device_id", selector: { device: { integration: GE_D } } }, { name: "items", selector: { number: { min: 0, max: 20, mode: "box" } } }], computeLabel: (s) => s.name === "items" ? "Látható tételek száma (alap: 5)" : "Tagság (üresen: mind)" }; }
  setConfig(c) { this._c = c || {}; this._k = null; if (this._h) this.hass = this._h; }
  getCardSize() { return 5; }
  getGridOptions() { return { columns: 12, min_columns: 6 }; }
  set hass(h) {
    this._h = h; const t = {}, csak = this._c?.device_id;
    for (const e of Object.values(h.entities || {})) if (e.platform === GE_D && (!csak || e.device_id === csak)) (t[e.device_id] ??= {})[e.translation_key] = e.entity_id;
    const k = JSON.stringify(Object.entries(t).map(([d, x]) => [h.devices?.[d]?.name_by_user, Object.values(x).map((i) => [i, h.states[i]?.state, h.states[i]?.attributes.ok, h.states[i]?.attributes.items])]));
    if (k === this._k) return; this._k = k; this._draw(Object.entries(t));
  }
  _draw(tagsagok) {
    const root = this.shadowRoot || this.attachShadow({ mode: "open" }), h = this._h, v = (i) => { const s = h.states[i]?.state; return s === "unknown" || s === "unavailable" ? undefined : s; };
    const ido = (s) => { if (!s) return "–"; const d = new Date(s), n = new Date(), o = `${d.getHours()}:${String(d.getMinutes()).padStart(2, "0")}`; return d.toDateString() === n.toDateString() ? `ma ${o}` : `${d.getMonth() + 1}. ${d.getDate()}. ${o}`; };
    const csempe = (id, ikon, nev) => id ? `<div class="z" data-e="${geEsc(id)}"><ha-icon icon="${ikon}"></ha-icon><span>${nev}</span><b>${geFt(v(id))}</b></div>` : "";
    const db = Number(this._c.items ?? 5), nap = (d) => { const [e, ho, n] = d.split("-").map(Number); return `${e === new Date().getFullYear() ? "" : `${e}. `}${ho}. ${n}.`; };
    const tetelek = (id) => {
      const t = (h.states[id]?.attributes.items || []); if (!db || !t.length) return "";
      const p = t.filter((i) => i.balance !== null).slice(0, 20).reverse(), lo = Math.min(...p.map((i) => i.balance)), hi = Math.max(...p.map((i) => i.balance));
      const y = (b) => (34 - (hi > lo ? (b - lo) / (hi - lo) : 0.5) * 28).toFixed(1), w = 300 / p.length;
      const vonal = p.length > 2 ? `<svg viewBox="0 0 300 40" preserveAspectRatio="none" role="img" aria-label="Egyenleg az utolsó tételek után"><path d="${p.map((i, n) => `${n ? "V" : "M0,"}${y(i.balance)}H${((n + 1) * w).toFixed(1)}`).join("")}"/></svg>` : "";
      return `<div class="t"><div class="tc">Utolsó tételek</div>${vonal}${t.slice(0, db).map((i) => `<div class="ts"><span><b>${geEsc(i.name || (i.amount === null ? "Tétel" : i.amount < 0 ? "Költés" : "Jóváírás"))}</b><small>${nap(i.date)}${i.pending ? " · zárolva" : ""}</small></span><span class="jo"><b class="${i.amount > 0 ? "pl" : "mi"}">${geFt(i.amount, 1)}</b>${i.balance === null ? "" : `<small>maradt ${geFt(i.balance)}</small>`}</span></div>`).join("")}</div>`;
    };
    const kartya = ([did, x]) => { const u = h.states[x.last_change], hiba = v(x.last_reading) === undefined || h.states[x.last_reading]?.attributes.ok === false;
    const nev = h.devices?.[did]?.name_by_user || h.devices?.[did]?.name || "Egészségpénztár";
    return `<ha-card><div class="k"${x.balance ? ` data-e="${geEsc(x.balance)}"` : ""}><div class="nev">${geEsc(nev)}</div><div class="chip"></div><div class="cim">Szabadon felhasználható</div><div class="ossz">${geFt(v(x.balance))}</div></div>
      <div class="g">${csempe(x.self_help, "mdi:hand-heart", "Ebből önsegélyező")}${csempe(x.unused_tax_credit, "mdi:cash-refund", "Szabad adókedvezmény")}${csempe(x.spent_this_month, "mdi:cart-outline", "Költés e hónapban")}${csempe(x.topped_up_this_month, "mdi:cash-plus", "Jóváírás e hónapban")}</div>
      ${v(x.last_change) !== undefined && !tetelek(x.last_item) ? `<div class="s"><span>Utolsó változás<br><small>${ido(u.attributes.time)}</small></span><b class="${Number(u.state) < 0 ? "mi" : "pl"}">${geFt(u.state, 1)}</b></div>` : ""}
      ${tetelek(x.last_item)}
      <div class="l">${hiba ? `<ha-icon icon="mdi:alert-circle-outline"></ha-icon><span>Nem sikerült frissíteni, az egyenleg régi lehet${v(x.last_reading) ? ` (${ido(v(x.last_reading))})` : ""}</span>` : `<span>Frissítve: ${ido(v(x.last_reading))}</span>`}${x.refresh ? `<button data-b="${geEsc(x.refresh)}">Frissítés</button>` : ""}</div>${x.code ? `<form class="kod" data-c="${geEsc(x.code)}"><input inputmode="numeric" autocomplete="one-time-code" maxlength="6" pattern="[0-9]{6}" required placeholder="6 jegyű kód" aria-label="Hitelesítő kód"><button>Frissítés</button><small role="status"></small></form>` : ""}</ha-card>`; };
    const ures = this._c?.device_id ? `<ha-card><p>A kártyán beállított tagság nem található.</p></ha-card>` : `<ha-card><div class="k"><div class="nev">Egészségpénztár</div><div class="chip"></div><div class="cim">Szabadon felhasználható</div><div class="ossz">– Ft</div></div><p>Még nincs hozzáadva. Add meg a pénztár portáljának belépési adatait, és az egyenleg itt jelenik meg.</p><a href="/config/integrations/dashboard/add?domain=${GE_D}">Pénztár hozzáadása</a></ha-card>`;
    root.innerHTML = `<style>${GE_CSS}</style>${tagsagok.length ? tagsagok.map(kartya).join("") : ures}`;
    root.querySelectorAll("[data-e]").forEach((e) => e.addEventListener("click", () => this.dispatchEvent(new CustomEvent("hass-more-info", { detail: { entityId: e.dataset.e }, bubbles: true, composed: true }))));
    root.querySelectorAll("[data-b]").forEach((b) => b.addEventListener("click", () => { b.disabled = true; b.textContent = "Lekérdezés…"; h.callService("button", "press", { entity_id: b.dataset.b }).finally(() => setTimeout(() => { this._k = null; this.hass = this._h; }, 5000)); }));
    root.querySelectorAll("form").forEach((f) => f.addEventListener("submit", (ev) => {
      ev.preventDefault(); const [mezo, gomb, uzenet] = f.children, value = mezo.value.trim();
      gomb.disabled = true; uzenet.textContent = "Lekérdezés…"; mezo.value = "";
      h.callService("text", "set_value", { entity_id: f.dataset.c, value }).then(() => { uzenet.textContent = "Kész."; }, (e) => { uzenet.textContent = e?.message || "Nem sikerült."; }).finally(() => { gomb.disabled = false; });
    }));
    root.querySelector("a")?.addEventListener("click", (e) => { e.preventDefault(); history.pushState(null, "", e.currentTarget.getAttribute("href")); window.dispatchEvent(new CustomEvent("location-changed")); });
  }
}
const GE_CSS = `
ha-card{padding:16px;margin-bottom:12px}ha-card:last-child{margin-bottom:0}
.k{position:relative;border-radius:16px;padding:18px 20px;color:#fff;min-height:150px;box-sizing:border-box;display:flex;flex-direction:column;background:linear-gradient(130deg,#24316e,#2f4394 55%,#b0408a);cursor:pointer}
.nev{font-size:14.5px;font-weight:600;padding-right:56px}.chip{position:absolute;right:20px;top:18px;width:38px;height:28px;border-radius:6px;background:linear-gradient(135deg,#f3d98b,#c9a14a)}
.cim{margin-top:auto;font-size:13px;opacity:.85}.ossz{font-size:34px;font-weight:700;line-height:1.15;white-space:nowrap}
.g{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;margin-top:12px}.z{border-radius:12px;padding:10px 12px;background:var(--secondary-background-color);cursor:pointer;display:grid;grid-template-columns:20px 1fr;column-gap:8px;align-items:center}.z ha-icon{--mdc-icon-size:18px;color:#2f4394}.z span{font-size:12.5px;color:var(--secondary-text-color)}.z b{grid-column:1/3;font-size:17px;font-weight:700;margin-top:4px;white-space:nowrap}
.s,.l{display:flex;justify-content:space-between;align-items:center;gap:10px;margin-top:12px;font-size:14px}.s small{color:var(--secondary-text-color)}.s b{font-size:16px;white-space:nowrap}.pl{color:#16a34a}.mi{color:var(--primary-text-color)}
.t{margin-top:14px}.tc{font-size:13px;font-weight:600;color:var(--secondary-text-color)}.t svg{display:block;width:100%;height:40px;margin:6px 0}.t path{fill:none;stroke:#2f4394;stroke-width:2;vector-effect:non-scaling-stroke}
.ts{display:flex;justify-content:space-between;gap:12px;padding:8px 0;border-top:1px solid var(--divider-color,#8883);font-size:14px}.ts span{min-width:0;display:flex;flex-direction:column}.ts span:first-child b{font-weight:500;overflow-wrap:anywhere}.ts small{font-size:12px;color:var(--secondary-text-color)}.ts .jo{flex:none;text-align:right;white-space:nowrap}
.kod{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:8px;margin-top:10px}.kod input{font:inherit;font-size:16px;letter-spacing:.12em;min-height:38px;box-sizing:border-box;padding:0 12px;border:1px solid var(--divider-color,#8888);border-radius:10px;background:var(--card-background-color,#fff);color:var(--primary-text-color)}.kod small{grid-column:1/3;font-size:12.5px;color:var(--secondary-text-color)}
.l{font-size:12.5px;color:var(--secondary-text-color)}.l span{flex:1}.l ha-icon{--mdc-icon-size:18px;color:#d97706}
button,a{font:inherit;font-size:13.5px;font-weight:600;min-height:38px;padding:0 14px;border:0;border-radius:10px;background:#2f4394;color:#fff;cursor:pointer}button:disabled{opacity:.6;cursor:default}a{display:inline-flex;align-items:center;text-decoration:none}
p{font-size:14px;color:var(--secondary-text-color);margin:14px 2px}`;
if (!customElements.get("egeszsegpenztar-card")) customElements.define("egeszsegpenztar-card", EgeszsegpenztarCard);
window.customCards = window.customCards || [];
if (!window.customCards.some((c) => c.type === "egeszsegpenztar-card")) window.customCards.push({ type: "egeszsegpenztar-card", name: "Egészségpénztár", description: "Egészségpénztári egyenleg", preview: false });
