/* ReMedina collaborator platform (decision #67). Vanilla JS, no framework, no money arithmetic here:
   every amount shown comes from the backend (/api/v1/collab/...). DEMO payments, no real money. */
"use strict";

const QS = new URLSearchParams(location.search);
const API = QS.get("api") || "/api/v1";
const MATS = ["pet", "can", "glass", "cardboard", "wood", "organic"];  // fixed order = fixed colours
const PAGES = ["supply", "create", "collaborators", "history", "payments", "reports", "end"];
const S = { lang: "fr", i18n: {}, profiles: [], profile: null, page: "supply", choice: null,
            create: { kind: null, text: "", parsed: null, est: null, order: null, paid: null, form: {} },
            end: { mission: null, photos: [], result: null, cash: null, check: null, qr: "" }, reco: null };

// ---------------------------------------------------------------- helpers
const $ = (sel, el = document) => el.querySelector(sel);
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
function t(key, vars = {}) {
  const d = S.i18n[S.lang] || {};
  let s = d[key] ?? (S.i18n.en || {})[key] ?? key;
  return s.replace(/\{(\w+)\}/g, (_, k) => (vars[k] ?? ""));
}
const locale = () => ({ fr: "fr-FR", en: "en-GB", ar: "ar-TN" }[S.lang]);
const nf = (x, d = 0) => (x == null || isNaN(x) ? "—" : new Intl.NumberFormat(locale(), { minimumFractionDigits: d, maximumFractionDigits: d }).format(x));
const tnd = (x) => `${nf(x, 3)} ${t("tnd")}`;
const kg = (x) => `${nf(x, x >= 100 ? 0 : 1)} ${t("kg")}`;
const matName = (m) => t("mat_" + m);
const chip = (st) => `<span class="chip st-${esc(st)}">${esc(t("st_" + st))}</span>`;

async function api(path, opts = {}) {
  const r = await fetch(API + path, opts);
  const ct = r.headers.get("content-type") || "";
  const body = ct.includes("json") ? await r.json() : await r.text();
  if (!r.ok) {
    const d = body && body.detail ? body.detail : body;
    const err = new Error((d && (d.message || d.error)) || r.statusText);
    err.code = d && d.error; err.status = r.status;
    throw err;
  }
  return body;
}
const post = (path, json) => api(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(json || {}) });

function toast(msg, bad = false) {
  const el = $("#toast");
  el.textContent = msg; el.className = "toast" + (bad ? " err" : ""); el.hidden = false;
  clearTimeout(toast._t); toast._t = setTimeout(() => (el.hidden = true), 4200);
}
const fail = (e) => toast(`${t("error")}: ${t("err_" + e.code) !== "err_" + e.code ? t("err_" + e.code) : e.message}`, true);

/* Pollueur icons: one small friendly monster per material (game identity). */
function pol(m, cls = "pol") {
  const c = `var(--m-${m})`;
  const eyes = `<circle cx="15" cy="21" r="3.2" fill="#fff"/><circle cx="25" cy="21" r="3.2" fill="#fff"/>
    <circle cx="15.8" cy="21.6" r="1.5" fill="#1d2733"/><circle cx="25.8" cy="21.6" r="1.5" fill="#1d2733"/>
    <path d="M16 28q4 3 8 0" stroke="#1d2733" stroke-width="1.6" fill="none" stroke-linecap="round"/>`;
  const body = {
    pet: `<rect x="16" y="2" width="8" height="6" rx="2" fill="${c}"/><rect x="8" y="7" width="24" height="31" rx="10" fill="${c}"/>`,
    can: `<rect x="8" y="5" width="24" height="32" rx="6" fill="${c}"/><rect x="8" y="9" width="24" height="3" fill="#fff" opacity=".5"/>`,
    glass: `<path d="M14 3h12v8l5 7v18a3 3 0 0 1-3 3H12a3 3 0 0 1-3-3V18l5-7z" fill="${c}"/>`,
    cardboard: `<path d="M6 12l14-7 14 7v22l-14 5-14-5z" fill="${c}"/><path d="M6 12l14 6 14-6M20 18v21" stroke="#fff" stroke-opacity=".45" stroke-width="1.5" fill="none"/>`,
    wood: `<rect x="5" y="9" width="30" height="27" rx="13" fill="${c}"/><circle cx="31" cy="22" r="1.4" fill="#fff" opacity=".6"/>`,
    organic: `<path d="M20 4c10 2 15 10 14 20-1 9-7 14-14 14S7 33 6 24C5 14 10 6 20 4z" fill="${c}"/><path d="M20 4c2 4 2 8 0 12" stroke="#fff" stroke-opacity=".5" stroke-width="1.6" fill="none"/>`,
  }[m] || `<circle cx="20" cy="21" r="16" fill="#999"/>`;
  return `<svg class="${cls}" viewBox="0 0 40 40" role="img" aria-label="${esc(matName(m))}">${body}${eyes}</svg>`;
}

const ICONS = {
  supply: '<path d="M3 7l9-4 9 4-9 4zM3 7v10l9 4 9-4V7M12 11v10"/>',
  create: '<circle cx="12" cy="12" r="9"/><path d="M12 8v8M8 12h8"/>',
  collaborators: '<circle cx="8" cy="9" r="3"/><circle cx="16" cy="9" r="3"/><path d="M2 20c1-4 4-5 6-5s5 1 6 5M12 20c1-3 3-4 4-4 2 0 5 1 6 4"/>',
  history: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  payments: '<rect x="3" y="6" width="18" height="13" rx="2"/><path d="M3 10h18M7 15h4"/>',
  reports: '<path d="M5 20V10M10 20V4M15 20v-7M20 20V8"/>',
  end: '<path d="M4 12l5 5L20 6"/>',
};

// ---------------------------------------------------------------- shell
function navTo(page, extra = "") { location.hash = `#/${page}${extra}`; }
function readHash() {
  const [p, q] = location.hash.replace(/^#\/?/, "").split("?");
  return { page: PAGES.includes(p) ? p : "supply", q: new URLSearchParams(q || "") };
}
function renderShell() {
  document.documentElement.lang = S.lang;
  document.documentElement.dir = S.lang === "ar" ? "rtl" : "ltr";
  document.title = `ReMedina — ${t("brand_sub")}`;
  document.querySelectorAll("[data-t]").forEach((el) => (el.textContent = t(el.dataset.t)));
  $("#nav").innerHTML = PAGES.map((p) => `<button data-page="${p}" class="${p === "end" ? "key" : ""}"
    ${S.page === p ? 'aria-current="page"' : ""}><svg viewBox="0 0 24 24" aria-hidden="true">${ICONS[p]}</svg><span>${esc(t("nav_" + p))}</span></button>`).join("");
  document.querySelectorAll(".langs button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.lang === S.lang)));
  $("#profile").innerHTML = S.profiles.map((p) => `<option value="${esc(p.id)}" ${S.profile && p.id === S.profile.id ? "selected" : ""}>${esc(p.name)} · ${esc(p.sector[S.lang] || p.sector.en)}</option>`).join("");
}
async function render() {
  const { page, q } = readHash();
  S.page = page; S.q = q;
  renderShell();
  const main = $("#main");
  main.innerHTML = `<div class="empty">${esc(t("loading"))}</div>`;
  try { main.innerHTML = await PAGE[page](); PAGE_AFTER[page]?.(); }
  catch (e) { main.innerHTML = `<div class="card"><b>${esc(t("error"))}</b><p class="muted">${esc(e.message)}</p></div>`; }
  checkOverflow();
}
function checkOverflow() {  // used by the headless screenshot test: RTL must never create horizontal scroll
  requestAnimationFrame(() => {
    const over = document.documentElement.scrollWidth > window.innerWidth + 1;
    document.body.dataset.overflow = String(over);
    document.body.dataset.rendered = S.page;
  });
}
const header = (title, sub = "", right = "") =>
  `<div class="ph"><div><h1>${esc(title)}</h1>${sub ? `<p>${sub}</p>` : ""}</div>${right}</div>`;

// ---------------------------------------------------------------- charts (single series per material, direct labels)
function bars(data, unitFn = kg) {  // data: [{m, v}]
  const max = Math.max(1, ...data.map((d) => d.v));
  return `<div class="bars">${data.map((d) => `<div class="bar-row" data-tip="${esc(matName(d.m))}: ${esc(unitFn(d.v))}">
     <div class="name">${pol(d.m, "pol s")}<span>${esc(matName(d.m))}</span></div>
     <div class="bar-track"><div class="bar-fill" style="width:${(100 * d.v / max).toFixed(1)}%;background:var(--m-${d.m})"></div></div>
     <div class="val">${esc(unitFn(d.v))}</div></div>`).join("")}</div>`;
}
function splitBar(parts) {  // parts: [{label, pct, color, value}]
  return `<div class="splitbar">${parts.map((p) => `<div style="flex:${p.pct};background:${p.color}" data-tip="${esc(p.label)}: ${esc(p.value)}">${p.pct >= 8 ? p.pct + "%" : ""}</div>`).join("")}</div>
    <div class="legend">${parts.map((p) => `<span><i style="background:${p.color}"></i>${esc(p.label)} · <b>${esc(p.value)}</b></span>`).join("")}</div>`;
}
document.addEventListener("mouseover", (e) => {
  const el = e.target.closest("[data-tip]"); const tip = $("#tip");
  if (!el) { tip.hidden = true; return; }
  tip.textContent = el.dataset.tip; tip.hidden = false;
});
document.addEventListener("mousemove", (e) => { const tip = $("#tip"); if (!tip.hidden) { tip.style.left = e.clientX + 14 + "px"; tip.style.top = e.clientY + 14 + "px"; } });

// ---------------------------------------------------------------- pages
const PAGE = {}, PAGE_AFTER = {};
const pid = () => S.profile.id;

PAGE.supply = async () => {
  const s = await api(`/collab/${pid()}/available-supply`);
  const tot = s.total_kg_by_material;
  const order = MATS.filter((m) => tot[m] != null);
  const needed = S.profile.materials_needed.length ? S.profile.materials_needed : S.profile.materials_declared;
  const kpis = order.map((m) => `<div class="kpi ${needed.includes(m) ? "accent" : ""}">${pol(m)}<div><div class="v">${nf(tot[m], 1)}<small>${t("kg")}</small></div>
      <div class="l">${esc(matName(m))}${needed.includes(m) ? " · " + esc(t("you_need")) : ""}</div></div></div>`).join("");
  const rows = s.by_neighbourhood.map((r) => `<tr><td><b>${esc(r.name)}</b></td><td class="n">${nf(r.distance_km, 1)} ${t("km")}</td><td class="n">${r.bags}</td>
      ${order.map((m) => { const v = (r.available_kg[m] || 0) + (r.in_missions_kg[m] || 0); return `<td class="n">${v ? nf(v, 1) : "—"}</td>`; }).join("")}
      <td class="n muted">${nf(Object.values(r.in_missions_kg).reduce((a, b) => a + b, 0), 1)}</td></tr>`).join("");
  const inc = s.incoming_missions.length ? `<div class="tbl-wrap"><table><thead><tr><th>${t("col_mission")}</th><th>${t("col_area")}</th><th>${t("col_worker")}</th><th class="n">${t("col_kg")}</th><th>${t("col_window")}</th><th>${t("col_status")}</th></tr></thead><tbody>
      ${s.incoming_missions.slice(0, 8).map((m) => `<tr><td class="mono">${esc(m.mission_id.slice(-6))}</td><td>${esc(m.area)}</td><td>${esc(m.worker_display || t("open_to_all"))}</td>
        <td class="n">${nf(Object.values(m.est_kg).reduce((a, b) => a + b, 0), 0)}</td><td class="mono">${esc(m.window || "")}</td><td>${chip(m.status)}</td></tr>`).join("")}</tbody></table></div>`
    : `<div class="empty">${esc(t("no_incoming"))}<br><button class="btn ochre" style="margin-top:10px" onclick="navTo('create')">${esc(t("nav_create"))}</button></div>`;
  return header(t("supply_title"), esc(t("supply_sub", { name: S.profile.name, city: S.profile.city })))
    + `<div class="kpis">${kpis}</div><div class="grid" style="margin-top:18px">
      <section class="card c5"><h2>${t("chart_kg_by_material")}</h2>${bars(order.map((m) => ({ m, v: tot[m] })))}<p class="small muted">${esc(t("supply_source"))}</p></section>
      <section class="card c7"><h2>${t("by_neighbourhood")}</h2><div class="tbl-wrap"><table><thead><tr><th>${t("col_neighbourhood")}</th><th class="n">${t("col_distance")}</th><th class="n">${t("col_bags")}</th>
        ${order.map((m) => `<th class="n">${pol(m, "pol s")}</th>`).join("")}<th class="n">${t("col_in_missions")}</th></tr></thead><tbody>${rows}</tbody></table></div></section>
      <section class="card c12"><h2>${t("incoming_missions")} <span class="sub">${s.incoming_missions.length}</span></h2>${inc}</section></div>`;
};

// ---------- create mission
PAGE.create = async () => {
  const c = S.create;
  if (!c.kind) c.kind = S.profile.role === "seller" ? "waste" : "need";
  const ex = (S.profile.example_text || {})[S.lang] || "";
  const f = c.form;
  const tabs = `<div class="tabs" role="tablist">${["need", "waste"].map((k) => `<button role="tab" aria-selected="${c.kind === k}" data-kind="${k}">${esc(t("tab_" + k))}</button>`).join("")}</div>`;
  let body = `<section class="card c12"><p class="muted" style="margin-top:0">${esc(t(c.kind === "need" ? "need_help" : "waste_help"))}</p>
    <label class="f">${esc(t("describe"))}<textarea id="ctext" placeholder="${esc(ex)}">${esc(c.text)}</textarea></label>
    <div class="fields" style="margin-top:12px">
      <label class="f">${esc(t("quantity"))}<input id="cqty" type="number" min="0" step="any" value="${esc(f.quantity ?? "")}"></label>
      <label class="f">${esc(t("unit"))}<select id="cunit"><option value="kg" ${f.unit !== "item" ? "selected" : ""}>${t("kg")}</option><option value="item" ${f.unit === "item" ? "selected" : ""}>${t("items")}</option></select></label>
      <div class="row"><button class="btn" id="aiRead">✦ ${esc(t("ai_read"))}</button><button class="btn ghost" id="exBtn">${esc(t("use_example"))}</button></div>
    </div></section>`;
  if (c.paid) body += paidView(c.paid);
  else if (c.parsed) body += aiCard(c);
  return header(t("create_title"), esc(t("create_sub")), tabs) + `<div class="grid">${body}</div>`;
};
function aiCard(c) {
  const p = c.parsed, f = c.form, est = c.est;
  if (!p.ok && !f.material) {
    return `<section class="card ai c12"><div class="ai-head"><span class="spark">✦</span>${esc(t("ai_not_sure"))}</div>
      <p>${esc(t("ai_missing"))}: <b>${p.missing.map((x) => esc(t("f_" + x))).join(", ")}</b></p></section>`;
  }
  const matched = Object.entries(p.matched || {}).filter(([, v]) => v).map(([k, v]) => `${esc(t("f_" + k))}: <mark>${esc(v)}</mark>`).join(" · ");
  const opts = MATS.map((m) => `<option value="${m}" ${f.material === m ? "selected" : ""}>${esc(matName(m))}</option>`).join("");
  const wt = est ? est.worker_type : p.worker_type;
  let dest = "";
  if (c.kind === "waste") {
    const d = S.choice && S.choice.kind === "waste" ? S.choice : (p.suggested_destination ? { partner_id: p.suggested_destination.company_id, name: p.suggested_destination.name, reason_key: p.suggested_destination.reason_key } : null);
    dest = `<div class="fact"><div class="k">${esc(t("destination"))}</div><div class="v">${d ? esc(d.name) : "—"}</div>
      <div class="small muted">${d && d.reason_key ? esc(t(d.reason_key, { mat: matName(f.material) })) : ""} <a href="#/collaborators">${esc(t("change"))}</a></div></div>`;
  } else if (S.choice && S.choice.kind === "need") {
    dest = `<div class="fact"><div class="k">${esc(t("source"))}</div><div class="v">${esc(S.choice.name)}</div><div class="small"><a href="#" id="dropSource">${esc(t("remove"))}</a></div></div>`;
  }
  const tot = est && est.totals;
  const estBlock = !est ? (c.estErr ? `<p class="badbox">${esc(c.estErr)}</p>` : "") : `
    <div class="kpis" style="margin-top:6px">
      <div class="kpi"><div><div class="v">${est.missions_count}</div><div class="l">${esc(t("missions_for_workers"))}</div></div></div>
      <div class="kpi accent"><div><div class="v">${nf(tot.total, 3)}<small>${t("tnd")}</small></div><div class="l">${esc(t("deposit_online"))}</div></div></div>
      <div class="kpi olive"><div><div class="v">${nf(tot.worker_share, 3)}<small>${t("tnd")}</small></div><div class="l">${esc(t("held_80"))}</div></div></div>
      <div class="kpi ochre"><div><div class="v">${nf(tot.remedina_20, 3)}<small>${t("tnd")}</small></div><div class="l">${esc(t("remedina_20"))}</div></div></div>
    </div>
    ${splitBar([{ label: t("worker_share"), pct: 80, color: "var(--olive)", value: tnd(tot.worker_share) },
                { label: t("protection"), pct: 5, color: "var(--blue)", value: tnd(tot.protection) },
                { label: t("equipment"), pct: 3, color: "var(--ochre)", value: tnd(tot.equipment) },
                { label: t("platform"), pct: 12, color: "var(--blue-deep)", value: tnd(tot.platform) }])}
    <div class="cashnote">💵 ${esc(t("cash_rule_estimate", { x: tnd(tot.worker_share) }))}</div>
    ${est.heat_blocked && est.heat_blocked.length ? `<p class="badbox">${esc(t("heat_blocked"))}</p>` : ""}
    <details><summary class="small muted">${esc(t("mission_plan"))} (${est.missions_count})</summary><div class="tbl-wrap"><table><thead><tr><th>#</th><th>${t("col_area")}</th><th class="n">${t("col_kg")}</th><th>${t("col_window")}</th><th class="n">${t("col_total")}</th></tr></thead><tbody>
      ${est.missions.map((m) => `<tr><td>${m.index}</td><td>${esc(m.area)}</td><td class="n">${nf(m.kg, 1)}</td><td class="mono">${esc(m.window || "—")}</td><td class="n">${nf(m.total, 3)}</td></tr>`).join("")}</tbody></table></div></details>
    <div class="row" style="margin-top:14px"><span class="demo-note">⚑ ${esc(t("demo_payment"))}</span><span class="sp"></span>
      <button class="btn ochre big" id="publish" ${est.heat_blocked && est.heat_blocked.length ? "disabled" : ""}>${esc(t("publish_pay", { x: tnd(tot.total) }))}</button></div>`;
  return `<section class="card ai c12"><div class="ai-head"><span class="spark">✦</span>${esc(t("ai_understood"))}
      <span class="sp"></span><span class="small muted">${esc(t("confidence"))} ${Math.round((p.confidence || 0) * 100)}%</span></div>
    <div class="small muted">${matched}</div>
    <div class="facts">
      <div class="fact"><div class="k">${esc(t("f_material"))}</div><div class="row">${pol(f.material, "pol s")}<select id="fmat">${opts}</select></div></div>
      <div class="fact"><div class="k">${esc(t("quantity"))}</div><div class="v">${nf(f.quantity, f.quantity % 1 ? 1 : 0)} ${esc(f.unit === "item" ? t("items") : t("kg"))}</div>
        <div class="small muted">${f.unit === "item" && est ? "≈ " + esc(kg(est.kg)) : ""}</div></div>
      <div class="fact"><div class="k">${esc(t("f_deadline"))}</div><input id="fdl" type="date" value="${esc(f.deadline || "")}"></div>
      <div class="fact"><div class="k">${esc(t("worker_type"))}</div><div class="v">${esc(t("wt_" + wt))}</div><div class="small muted">${esc(t(c.kind === "need" && !(S.choice && S.choice.kind === "need") ? "wt_rule_need" : "wt_rule_waste"))}</div></div>
      ${dest}
    </div>${estBlock}</section>`;
}
function paidView(paid) {
  const o = paid.order;
  return `<section class="card c12"><div class="okbox">✓ ${esc(t("published_ok", { n: paid.missions.length, x: tnd(o.deposit_total) }))}</div>
    <p class="muted">${esc(t("published_next"))}</p>
    <div class="tbl-wrap"><table><thead><tr><th>${t("col_mission")}</th><th>${t("col_area")}</th><th>${t("col_worker")}</th><th class="n">${t("col_kg")}</th><th class="n">${t("col_total")}</th><th>${t("col_status")}</th></tr></thead><tbody>
    ${paid.missions.map((m) => `<tr><td class="mono">${esc(m.mission_id.slice(-6))}</td><td>${esc(m.area)}</td><td>${esc(m.worker_id ? m.worker_id.replace("w-", "") : t("open_to_all"))}</td><td class="n">${nf(Object.values(m.est_kg)[0], 1)}</td><td class="n">${nf(m.total_tnd, 3)}</td><td>${chip(m.status)}</td></tr>`).join("")}</tbody></table></div>
    <div class="row" style="margin-top:12px"><button class="btn ghost" id="newOrder">${esc(t("new_order"))}</button><button class="btn" onclick="navTo('payments')">${esc(t("nav_payments"))}</button></div></section>`;
}
PAGE_AFTER.create = () => {
  const c = S.create;
  document.querySelectorAll("[data-kind]").forEach((b) => (b.onclick = () => { c.kind = b.dataset.kind; c.parsed = c.est = c.paid = null; c.form = {}; render(); }));
  $("#exBtn").onclick = () => { $("#ctext").value = (S.profile.example_text || {})[S.lang] || ""; };
  $("#aiRead").onclick = aiRead;
  $("#ctext").onkeydown = (e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) aiRead(); };
  const onEdit = async () => {
    c.form.material = $("#fmat")?.value || c.form.material;
    c.form.quantity = parseFloat($("#cqty").value) || c.form.quantity;
    c.form.unit = $("#cunit").value; c.form.deadline = $("#fdl")?.value || null;
    await estimate(); render();
  };
  $("#fmat") && ($("#fmat").onchange = onEdit);
  $("#fdl") && ($("#fdl").onchange = () => (c.form.deadline = $("#fdl").value));
  if (c.parsed) { $("#cqty").onchange = onEdit; $("#cunit").onchange = onEdit; }
  $("#publish") && ($("#publish").onclick = publish);
  $("#newOrder") && ($("#newOrder").onclick = () => { S.create = { kind: c.kind, text: "", parsed: null, est: null, paid: null, form: {} }; render(); });
  $("#dropSource") && ($("#dropSource").onclick = async (e) => { e.preventDefault(); S.choice = null; await estimate(); render(); });
};
async function aiRead() {
  const c = S.create;
  c.text = $("#ctext").value.trim() || $("#ctext").placeholder;
  try {
    const p = await post("/collab/ai/parse", { text: c.text, kind: c.kind, collab_id: pid() });
    c.parsed = p; c.paid = null;
    const qty = parseFloat($("#cqty").value);
    c.form = { material: p.material, quantity: p.quantity ?? (qty || null), unit: p.quantity != null ? p.unit : $("#cunit").value, deadline: p.deadline };
    if (c.kind === "waste" && p.suggested_destination && !(S.choice && S.choice.kind === "waste" && S.choice.material === p.material)) {
      S.choice = { kind: "waste", partner_id: p.suggested_destination.company_id, name: p.suggested_destination.name,
                   reason_key: p.suggested_destination.reason_key, material: p.material };
    }
    if (c.form.material && c.form.quantity) await estimate(); else c.est = null;
    render();
  } catch (e) { fail(e); }
}
function orderBody() {
  const c = S.create, f = c.form;
  const b = { kind: c.kind, material: f.material, quantity: f.quantity, unit: f.unit || "kg", deadline: f.deadline || null,
              text: c.text, parsed: c.parsed };
  if (c.kind === "waste" && S.choice && S.choice.kind === "waste") b.to_partner_id = S.choice.partner_id;
  if (c.kind === "need" && S.choice && S.choice.kind === "need") b.from_partner_id = S.choice.partner_id;
  return b;
}
async function estimate() {
  const c = S.create; c.estErr = null;
  try { c.est = await post(`/collab/${pid()}/estimate`, orderBody()); }
  catch (e) { c.est = null; c.estErr = t("err_" + e.code) !== "err_" + e.code ? t("err_" + e.code) : e.message; }
}
async function publish() {
  const c = S.create;
  try {
    const o = await post(`/collab/${pid()}/orders`, orderBody());
    c.order = o; openCheckout(o);
  } catch (e) { fail(e); }
}
function openCheckout(o) {
  const m = $("#modal");
  m.innerHTML = `<div class="card checkout" role="dialog" aria-modal="true" aria-labelledby="coT">
    <h2 id="coT">🔒 ${esc(t("checkout_title"))}</h2><div class="demo-note">⚑ ${esc(t("demo_payment"))}</div>
    <p class="muted">${esc(t("checkout_for", { name: S.profile.name }))}</p><div class="amount">${esc(tnd(o.deposit_total))}</div>
    <p class="small muted">${esc(t("checkout_split", { held: tnd(o.plan.totals.worker_share), cut: tnd(o.plan.totals.remedina_20) }))}</p>
    <div class="fields"><label class="f">${esc(t("card_number"))}<input value="4242 4242 4242 4242" inputmode="numeric" class="mono"></label>
      <label class="f">${esc(t("card_exp"))}<input value="12/29" class="mono"></label></div>
    <div class="row" style="margin-top:16px"><button class="btn ghost" id="coCancel">${esc(t("cancel"))}</button><span class="sp"></span>
      <button class="btn ochre" id="coPay">${esc(t("pay_demo", { x: tnd(o.deposit_total) }))}</button></div></div>`;
  m.hidden = false;
  $("#coCancel").onclick = () => (m.hidden = true);
  $("#coPay").onclick = async () => {
    $("#coPay").disabled = true;
    try { S.create.paid = await post(`/collab/orders/${o.order_id}/pay`, { card_last4: "4242" }); m.hidden = true; toast(t("paid_toast")); render(); }
    catch (e) { m.hidden = true; fail(e); }
  };
}

// ---------- collaborators
PAGE.collaborators = async () => {
  const r = S.reco || (S.reco = { kind: S.profile.role === "seller" ? "waste" : "need", material: null, kg: 300 });
  if (!r.material) r.material = (r.kind === "need" ? S.profile.materials_needed[0] : S.profile.materials_declared[0]) || "pet";
  const res = await api(`/collab/${pid()}/recommendations?material=${r.material}&kind=${r.kind}&kg=${r.kg}`);
  const tabs = `<div class="tabs" role="tablist">${["need", "waste"].map((k) => `<button role="tab" aria-selected="${r.kind === k}" data-rk="${k}">${esc(t("reco_tab_" + k))}</button>`).join("")}</div>`;
  const maxScore = Math.max(1e-9, ...res.results.map((x) => x.score));
  const cards = res.results.length ? res.results.map((x) => `<article class="card"><div class="rank">${x.rank}</div>
      <h3>${esc(x.name)}</h3><div class="small muted">${esc(x.city)} · <span class="demo-tag">DEMO</span></div>
      <div class="reason">★ ${esc(t(x.reason_key, { mat: matName(r.material), kg: nf(r.kg) }))}</div>
      <div class="metrics"><span>${esc(t("distance"))}</span><b>${nf(x.distance_km, 1)} ${t("km")}</b>
        <span>${esc(t(r.kind === "waste" ? "price_paid" : "price_asked"))}</span><b>${nf(x.price_tnd_per_kg, 3)} ${t("tnd")}/${t("kg")}</b>
        <span>${esc(t("capacity"))}</span><b>${nf(x.capacity_kg_week)} ${t("kg")}/${t("week")}</b>
        <span>${esc(t("rating"))}</span><b>${"★".repeat(Math.round(x.rating))}<span class="muted">${"★".repeat(5 - Math.round(x.rating))}</span> ${nf(x.rating, 1)}</b></div>
      <div class="small muted">${esc(t("score"))} ${nf(x.score, 2)}</div><div class="score" data-tip="${esc(t("score_parts"))}: ${Object.entries(x.parts).map(([k, v]) => t("p_" + k) + " " + nf(v, 2)).join(" · ")}"><div style="width:${(100 * x.score / maxScore).toFixed(0)}%"></div></div>
      <button class="btn ${x.rank === 1 ? "ochre" : "ghost"}" data-use="${esc(x.company_id)}" data-name="${esc(x.name)}" data-reason="${esc(x.reason_key)}">${esc(t(r.kind === "waste" ? "use_destination" : "use_source"))}</button></article>`).join("")
    : `<div class="empty">${esc(t("no_reco"))}</div>`;
  return header(t("collab_title"), esc(t("collab_sub")), tabs) + `<section class="card" style="margin-bottom:18px"><div class="fields">
      <label class="f">${esc(t("f_material"))}<select id="rmat">${MATS.map((m) => `<option value="${m}" ${m === r.material ? "selected" : ""}>${esc(matName(m))}</option>`).join("")}</select></label>
      <label class="f">${esc(t("quantity"))} (${t("kg")})<input id="rkg" type="number" min="1" value="${r.kg}"></label>
      <div class="small muted">${esc(t("reco_explain"))}</div></div></section><div class="reco">${cards}</div>
      <p class="small muted">${esc(t("reco_dataset"))}</p>`;
};
PAGE_AFTER.collaborators = () => {
  document.querySelectorAll("[data-rk]").forEach((b) => (b.onclick = () => { S.reco.kind = b.dataset.rk; S.reco.material = null; render(); }));
  $("#rmat").onchange = () => { S.reco.material = $("#rmat").value; render(); };
  $("#rkg").onchange = () => { S.reco.kg = Math.max(1, parseFloat($("#rkg").value) || 1); render(); };
  document.querySelectorAll("[data-use]").forEach((b) => (b.onclick = async () => {
    try {
      const p = await post(`/collab/${pid()}/recommendations/${b.dataset.use}/use`);
      S.choice = { kind: S.reco.kind, partner_id: p.partner_id, name: p.name, reason_key: b.dataset.reason, material: S.reco.material };
      S.create.kind = S.reco.kind;
      if (S.create.form.material) { await estimate(); }
      toast(t("chosen_toast", { name: p.name })); navTo("create");
    } catch (e) { fail(e); }
  }));
};

// ---------- history
PAGE.history = async () => {
  const q = S.hist || (S.hist = { status: "", material: "", from: "", to: "" });
  const params = new URLSearchParams(Object.entries({ status: q.status, material: q.material, date_from: q.from, date_to: q.to }).filter(([, v]) => v));
  const rows = await api(`/collab/${pid()}/missions?${params}`);
  const sts = ["offered", "accepted", "in_progress", "paused", "delivered_verified", "needs_review", "payment_dispute", "completed"];
  const body = rows.length ? rows.map((r) => `<tr><td class="mono">${esc(r.date)}</td><td class="mono">${esc(r.mission_id.slice(-6))}</td><td>${esc(t("kind_" + r.kind))}</td>
      <td>${r.materials.map((m) => pol(m, "pol s")).join("")}</td><td class="n">${nf(Object.values(r.est_kg).reduce((a, b) => a + b, 0), 1)}</td>
      <td class="n">${Object.keys(r.real_kg).length ? nf(Object.values(r.real_kg).reduce((a, b) => a + b, 0), 1) : "—"}</td>
      <td>${esc(r.worker_display || t("open_to_all"))} <span class="small muted">${esc(t("wt_" + r.worker_type))}</span></td><td>${chip(r.status)}</td>
      <td class="n">${nf(r.total_tnd, 3)}</td><td>${r.escrow_status ? chip(r.escrow_status) : "—"}</td></tr>`).join("")
    : `<tr><td colspan="10"><div class="empty">${esc(t("no_rows"))}</div></td></tr>`;
  return header(t("history_title"), esc(t("history_sub"))) + `<section class="card" style="margin-bottom:18px"><div class="fields">
      <label class="f">${esc(t("col_status"))}<select id="hst"><option value="">${esc(t("all"))}</option>${sts.map((s) => `<option value="${s}" ${q.status === s ? "selected" : ""}>${esc(t("st_" + s))}</option>`).join("")}</select></label>
      <label class="f">${esc(t("f_material"))}<select id="hmat"><option value="">${esc(t("all"))}</option>${MATS.map((m) => `<option value="${m}" ${q.material === m ? "selected" : ""}>${esc(matName(m))}</option>`).join("")}</select></label>
      <label class="f">${esc(t("date_from"))}<input id="hfrom" type="date" value="${esc(q.from)}"></label>
      <label class="f">${esc(t("date_to"))}<input id="hto" type="date" value="${esc(q.to)}"></label></div></section>
    <section class="card"><h2>${esc(t("missions"))} <span class="sub">${rows.length}</span></h2><div class="tbl-wrap"><table><thead><tr>
      <th>${t("col_date")}</th><th>${t("col_mission")}</th><th>${t("col_kind")}</th><th>${t("f_material")}</th><th class="n">${t("col_est_kg")}</th><th class="n">${t("col_real_kg")}</th>
      <th>${t("col_worker")}</th><th>${t("col_status")}</th><th class="n">${t("col_total")}</th><th>${t("col_hold")}</th></tr></thead><tbody>${body}</tbody></table></div></section>`;
};
PAGE_AFTER.history = () => {
  const upd = () => { Object.assign(S.hist, { status: $("#hst").value, material: $("#hmat").value, from: $("#hfrom").value, to: $("#hto").value }); render(); };
  ["#hst", "#hmat", "#hfrom", "#hto"].forEach((s) => ($(s).onchange = upd));
};

// ---------- payments
PAGE.payments = async () => {
  const p = await api(`/collab/${pid()}/payments`);
  const T = p.totals;
  const k = (v, l, cls = "") => `<div class="kpi ${cls}"><div><div class="v">${nf(v, 3)}<small>${t("tnd")}</small></div><div class="l">${esc(l)}</div></div></div>`;
  const disputes = p.rows.filter((r) => r.status === "disputed");
  const rows = p.rows.length ? p.rows.map((r) => `<tr><td class="mono">${esc(r.mission_id.slice(-6))}</td><td>${r.material ? pol(r.material, "pol s") : ""}</td><td>${esc(r.worker_display || "—")}</td>
      <td class="n">${nf(r.deposit, 3)}</td><td class="n">${nf(r.remedina_20, 3)}</td><td class="n">${nf(r.held, 3)}</td><td class="n">${r.cash_to_pay != null ? nf(r.cash_to_pay, 3) : "—"}</td>
      <td>${chip(r.status)}</td><td class="n">${r.released_amount ? nf(r.released_amount, 3) : r.used_for_worker ? `<span class="muted">${esc(t("used_for_worker"))}</span> ${nf(r.used_for_worker, 3)}` : "—"}</td></tr>`).join("")
    : `<tr><td colspan="9"><div class="empty">${esc(t("no_payments"))}</div></td></tr>`;
  return header(t("payments_title"), esc(t("payments_sub")), `<span class="demo-note">⚑ ${esc(t("demo_payment"))}</span>`)
    + `<div class="cashnote">💵 ${esc(t("cash_rule"))}</div>
    <div class="kpis">${k(T.deposits_paid, t("deposits_paid"), "accent")}${k(T.remedina_20, t("remedina_20"))}${k(T.held_now, t("held_now"), "olive")}
      ${k(T.cash_paid_to_workers, t("cash_paid"), "ochre")}${k(T.released, t("released"))}
      <div class="kpi ${T.disputes ? "terra" : ""}"><div><div class="v">${T.disputes}</div><div class="l">${esc(t("disputes"))}</div></div></div></div>
    <div class="grid" style="margin-top:18px"><section class="card c5"><h2>${esc(t("how_split"))}</h2>
      ${splitBar([{ label: t("held_80"), pct: 80, color: "var(--olive)", value: tnd(T.held_total) },
                  { label: t("protection"), pct: 5, color: "var(--blue)", value: tnd(T.protection) },
                  { label: t("equipment"), pct: 3, color: "var(--ochre)", value: tnd(T.equipment) },
                  { label: t("platform"), pct: 12, color: "var(--blue-deep)", value: tnd(T.platform) }])}
      <ol class="small" style="padding-inline-start:18px;margin-bottom:0"><li>${esc(t("flow_1"))}</li><li>${esc(t("flow_2"))}</li><li>${esc(t("flow_3"))}</li><li>${esc(t("flow_4"))}</li></ol></section>
    <section class="card c7"><h2>${esc(t("disputes"))}</h2>${disputes.length ? disputes.map((d) => `<div class="badbox" style="margin-bottom:8px">⚠ ${esc(t("dispute_line", { m: d.mission_id.slice(-6), w: d.worker_display || "", x: tnd(d.cash_to_pay) }))}</div>`).join("") : `<div class="okbox">✓ ${esc(t("no_disputes"))}</div>`}</section>
    <section class="card c12"><h2>${esc(t("holds"))} <span class="sub">${p.rows.length}</span></h2><div class="tbl-wrap"><table><thead><tr><th>${t("col_mission")}</th><th>${t("f_material")}</th><th>${t("col_worker")}</th>
      <th class="n">${t("col_deposit")}</th><th class="n">20%</th><th class="n">${t("col_held")}</th><th class="n">${t("col_cash")}</th><th>${t("col_status")}</th><th class="n">${t("col_released")}</th></tr></thead><tbody>${rows}</tbody></table></div></section></div>`;
};

// ---------- reports
PAGE.reports = async () => {
  const [esg, hist] = await Promise.all([api(`/collab/${pid()}/reports/esg`), api(`/collab/${pid()}/missions`)]);
  const byStatus = {};
  hist.forEach((r) => (byStatus[r.status] = (byStatus[r.status] || 0) + 1));
  const k = (v, l, cls = "") => `<div class="kpi ${cls}"><div><div class="v">${v}</div><div class="l">${esc(l)}</div></div></div>`;
  const factors = MATS.filter((m) => esg.co2_factors[m] != null).map((m) => `${matName(m)} ${nf(esg.co2_factors[m], 1)}`).join(" · ");
  return header(t("reports_title"), esc(t("reports_sub")), `<div class="row no-print">
      <a class="btn ghost" href="${API}/collab/${pid()}/reports/esg.csv" download>⬇ ${esc(t("csv_esg"))}</a>
      <a class="btn ghost" href="${API}/collab/${pid()}/reports/missions.csv" download>⬇ ${esc(t("csv_missions"))}</a>
      <button class="btn" onclick="window.print()">🖨 ${esc(t("print_pdf"))}</button></div>`)
    + `<div class="kpis">${k(`${nf(esg.total_kg, 1)}<small>${t("kg")}</small>`, t("kg_recycled"), "accent")}${k(`${nf(esg.co2e_avoided_kg, 1)}<small>${t("kg")}</small>`, t("co2_avoided"), "olive")}
      ${k(esg.workers_paid, t("workers_paid"))}${k(`${nf(esg.worker_income_paid, 3)}<small>${t("tnd")}</small>`, t("worker_income"))}
      ${k(`${nf(esg.protection_contributions, 3)}<small>${t("tnd")}</small>`, t("protection_contrib"), "ochre")}</div>
    <div class="grid" style="margin-top:18px"><section class="card c7"><h2>${esc(t("kg_by_material"))}</h2>
      ${esg.by_material.length ? bars(esg.by_material.map((x) => ({ m: x.material, v: x.kg }))) : `<div class="empty">${esc(t("no_rows"))}</div>`}
      <div class="tbl-wrap" style="margin-top:12px"><table><thead><tr><th>${t("f_material")}</th><th class="n">${t("col_kg")}</th><th class="n">${t("co2_factor")}</th><th class="n">${t("co2_avoided")}</th></tr></thead><tbody>
      ${esg.by_material.map((x) => `<tr><td>${pol(x.material, "pol s")} ${esc(matName(x.material))}</td><td class="n">${nf(x.kg, 1)}</td><td class="n">× ${nf(x.co2_factor, 1)}</td><td class="n">${nf(x.co2e_avoided_kg, 1)} ${t("kg")}</td></tr>`).join("")}</tbody></table></div></section>
    <section class="card c5"><h2>${esc(t("co2_formula_title"))}</h2><p class="mono" style="white-space:normal;background:#faf8f2;padding:10px;border-radius:10px">CO₂e = Σ kg × factor</p>
      <p class="small">${esc(t("co2_formula_text"))}</p><p class="small muted">${esc(factors)} (${t("kg")} CO₂e / ${t("kg")}) — DEMO</p>
      <h2 style="margin-top:16px">${esc(t("mission_report"))}</h2><div class="row">${Object.entries(byStatus).map(([s, n]) => `${chip(s)} <b>${n}</b>`).join(" ")}</div>
      <p class="small muted">${esc(t("missions_done", { n: esg.missions_done }))} · ${esc(t("disputes"))}: ${esg.disputes}</p></section></div>`;
};

// ---------- declare end of mission
PAGE.end = async () => {
  const E = S.end;
  const step = E.cash ? 4 : E.result ? 3 : E.mission ? 2 : 1;
  const steps = `<div class="steps">${[1, 2, 3, 4].map((i) => `<span class="${i === step ? "on" : i < step ? "done" : ""}">${i}. ${esc(t("end_step_" + i))}</span>`).join("")}</div>`;
  let body = "";
  if (!E.mission) {
    const list = await api(`/collab/${pid()}/arriving${E.qr ? "?worker_qr=" + encodeURIComponent(E.qr) : ""}`).catch((e) => { fail(e); return []; });
    body = `<section class="card c12"><h2>${esc(t("arriving"))}</h2><div class="row" style="margin-bottom:12px">
        <input id="qr" placeholder="CARD-0001" value="${esc(E.qr)}" class="mono" style="max-width:220px"><button class="btn ghost" id="qrGo">${esc(t("find_by_card"))}</button>
        <button class="btn ghost" id="qrScan">📷 ${esc(t("scan_card"))}</button><video id="qrVideo" playsinline hidden style="max-width:240px;border-radius:12px"></video></div>
      ${list.length ? `<div class="mcards">${list.map((m) => `<button class="card mcard" data-mid="${esc(m.mission_id)}"><div class="row">${m.materials.map((x) => pol(x)).join("")}<div><b>${esc(m.worker_display || "—")}</b>
          <div class="small muted">${esc(t("wt_" + m.worker_type))} · ${esc(m.area)}</div></div></div>
          <div class="row" style="margin-top:8px">${chip(m.status)}<span class="sp"></span><b>${nf(Object.values(m.est_kg).reduce((a, b) => a + b, 0), 1)} ${t("kg")}</b></div>
          <div class="small muted mono">${esc(m.mission_id)}</div></button>`).join("")}</div>`
        : `<div class="empty">${esc(t("no_arriving"))}</div>`}</section>`;
  } else if (!E.result) {
    const m = E.mission;
    const counts = {}, low = {};
    let status = E.photos.length ? "ok" : "none";
    E.photos.forEach((p) => {
      if (!p.det) { status = "pending"; return; }
      if (p.det.status !== "ok") { status = p.det.status; return; }
      p.det.detections.forEach((d) => { const tgt = d.label === "cardboard" ? low : counts; tgt[d.label] = (tgt[d.label] || 0) + 1; });
    });
    const countTxt = Object.keys(counts).length ? Object.entries(counts).map(([k, n]) => `${n} ${esc(t("items_" + k))}`).join(", ") : t("ai_counted_none");
    body = `<section class="card c7"><h2>${esc(t("photos_title"))}</h2>
        <div class="drop"><label class="btn">📷 ${esc(t("take_photo"))}<input id="ph" type="file" accept="image/*" capture="environment" multiple hidden></label>
          <label class="btn ghost">🖼 ${esc(t("upload_photos"))}<input id="ph2" type="file" accept="image/*" multiple hidden></label>
          <button class="btn ghost" id="phDemo">${esc(t("demo_photo"))}</button></div>
        <div class="photos" style="margin-top:12px">${E.photos.map((p, i) => `<div class="photo"><canvas id="cv${i}"></canvas><div class="cap">${p.det ? (p.det.status === "ok" ? `${p.det.detections.length} ${esc(t("detections"))}` : esc(t("vision_" + p.det.status))) : esc(t("analysing"))}</div></div>`).join("")}</div>
        ${E.photos.length ? `<p class="counted">✦ ${esc(t("ai_counted"))}: ${countTxt}</p>` : ""}
        ${Object.keys(low).length ? `<p class="small" style="color:#8a4b00">⚠ ${esc(t("low_conf_note", { n: low.cardboard || 0 }))}</p>` : ""}
        ${status !== "ok" && status !== "none" && status !== "pending" ? `<p class="small muted">${esc(t("vision_" + status))} — ${esc(t("weight_only"))}</p>` : ""}</section>
      <section class="card c5"><h2>${esc(t("weights_title"))}</h2><p class="small muted">${esc(t("weights_help"))}</p>
        ${Object.entries(m.est_kg).map(([mat, v]) => `<label class="f" style="margin-bottom:10px"><span class="row">${pol(mat, "pol s")} ${esc(matName(mat))} · ${esc(t("expected"))} ${nf(v, 1)} ${t("kg")}</span>
          <input type="number" step="0.1" min="0" data-w="${mat}" value="${v}"></label>`).join("")}
        <div class="row"><button class="btn ghost" id="endBack">${esc(t("back"))}</button><span class="sp"></span><button class="btn ochre" id="endGo">${esc(t("verify"))}</button></div></section>`;
  } else if (!E.cash) {
    const r = E.result, v = r.verification;
    body = `<section class="card c12"><div class="row">${chip(v.status)}<span class="small muted">${v.reasons.length ? v.reasons.map((x) => esc(t("reason_" + x.replace(/_(pet|can|glass|cardboard|organic|wood)$/, "")))).join(" · ") : esc(t("verified_ok"))}</span></div>
        ${v.status === "needs_review" ? `<p class="small">${esc(t("needs_review_note"))}</p>` : ""}</section>
      <section class="card paybig c12"><div class="cash">${esc(t("cash_only"))}</div><div>${esc(t("pay_worker_now", { w: E.mission.worker_display || "" }))}</div>
        <div class="amt">${esc(tnd(r.amount_to_pay))}</div><p>${esc(t("cash_rule_now", { x: tnd(r.amount_to_pay) }))}</p>
        <button class="btn big" id="cashPaid">✓ ${esc(t("i_paid_cash"))}</button></section>`;
  } else {
    const ch = E.check;
    const ans = ch && ch.worker_answer;
    body = `<section class="card c12"><div class="call">${ans ? "" : `<div class="pulse">☎</div>`}<div><h2 style="margin:0">${esc(t(ans ? "call_done" : "call_running", { w: E.mission.worker_display || "" }))}</h2>
        <p class="muted" style="margin:4px 0">${esc(t("call_explain", { x: tnd(E.result.amount_to_pay) }))}</p></div></div>
      ${ans === "yes" ? `<div class="okbox" style="margin-top:12px">✓ ${esc(t("answer_yes", { x: tnd(ch.released_amount) }))}</div>`
        : ans === "no" ? `<div class="badbox" style="margin-top:12px">⚠ ${esc(t("answer_no", { x: tnd(ch.used_for_worker) }))}</div>`
        : `<div class="row" style="margin-top:14px"><span class="demo-note">⚑ ${esc(t("simulate_note"))}</span><span class="sp"></span>
            <button class="btn olive" id="simYes">1 · ${esc(t("sim_yes"))}</button><button class="btn terra" id="simNo">2 · ${esc(t("sim_no"))}</button></div>`}
      <div class="row" style="margin-top:14px"><button class="btn ghost" id="endNew">${esc(t("next_mission"))}</button><button class="btn ghost" onclick="navTo('payments')">${esc(t("nav_payments"))}</button></div></section>`;
  }
  return header(t("end_title"), esc(t("end_sub"))) + steps + `<div class="grid">${body}</div>`;
};
PAGE_AFTER.end = () => {
  const E = S.end;
  document.querySelectorAll("[data-mid]").forEach((b) => (b.onclick = () => selectMission(b.dataset.mid)));
  $("#qrGo") && ($("#qrGo").onclick = () => { E.qr = $("#qr").value.trim(); render(); });
  $("#qrScan") && ($("#qrScan").onclick = scanCard);
  const onFiles = (ev) => addPhotos([...ev.target.files]);
  $("#ph") && ($("#ph").onchange = onFiles); $("#ph2") && ($("#ph2").onchange = onFiles);
  $("#phDemo") && ($("#phDemo").onclick = () => addPhotoFromUrl("demo_delivery.jpg"));
  $("#endBack") && ($("#endBack").onclick = () => { S.end = { ...E, mission: null, photos: [] }; render(); });
  $("#endGo") && ($("#endGo").onclick = submitEnd);
  $("#cashPaid") && ($("#cashPaid").onclick = cashPaid);
  $("#simYes") && ($("#simYes").onclick = () => simulateAnswer(true));
  $("#simNo") && ($("#simNo").onclick = () => simulateAnswer(false));
  $("#endNew") && ($("#endNew").onclick = () => { clearInterval(E.poll); S.end = { mission: null, photos: [], result: null, cash: null, check: null, qr: "" }; render(); });
  E.photos.forEach((p, i) => drawPhoto(p, $("#cv" + i)));
};
async function selectMission(id) {
  const list = await api(`/collab/${pid()}/arriving`);
  S.end.mission = list.find((m) => m.mission_id === id) || null; S.end.photos = [];
  render();
}
async function scanCard() {
  if (!("BarcodeDetector" in window)) { toast(t("scan_unsupported"), true); return; }
  const v = $("#qrVideo");
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" } });
    v.srcObject = stream; v.hidden = false; await v.play();
    const det = new BarcodeDetector({ formats: ["qr_code"] });
    const tick = async () => {
      const codes = await det.detect(v).catch(() => []);
      if (codes.length) { stream.getTracks().forEach((x) => x.stop()); S.end.qr = codes[0].rawValue; render(); return; }
      if (!v.hidden) requestAnimationFrame(tick);
    };
    tick();
  } catch (e) { toast(t("scan_unsupported"), true); }
}
function addPhotos(files) {
  files.forEach((f) => { const p = { file: f, url: URL.createObjectURL(f), det: null }; S.end.photos.push(p); detect(p); });
  render();
}
async function addPhotoFromUrl(url) {
  const blob = await (await fetch(url)).blob();
  addPhotos([new File([blob], url.split("/").pop(), { type: blob.type || "image/jpeg" })]);
}
async function detect(p) {
  const fd = new FormData(); fd.append("image", p.file);
  try { p.det = await api("/vision/detect", { method: "POST", body: fd }); } catch (e) { p.det = { status: "error", detections: [] }; }
  if (S.page === "end") render();
}
function drawPhoto(p, cv) {
  if (!cv) return;
  const img = new Image();
  img.onload = () => {
    cv.width = img.naturalWidth; cv.height = img.naturalHeight;
    const g = cv.getContext("2d"); g.drawImage(img, 0, 0);
    const lw = Math.max(2, img.naturalWidth / 220), fs = Math.max(11, img.naturalWidth / 28);
    ((p.det && p.det.detections) || []).forEach((d) => {
      const [x1, y1, x2, y2] = d.box || [0, 0, 0, 0];
      const col = getComputedStyle(document.documentElement).getPropertyValue(`--m-${d.label}`).trim() || "#fff";
      g.lineWidth = lw; g.strokeStyle = col; g.setLineDash(d.label === "cardboard" ? [lw * 3, lw * 2] : []);
      g.strokeRect(x1, y1, x2 - x1, y2 - y1);
      const label = `${matName(d.label)} ${Math.round(d.confidence * 100)}%`;
      g.font = `700 ${fs}px Segoe UI, sans-serif`; const w = g.measureText(label).width + 8;
      g.fillStyle = col; g.fillRect(x1, Math.max(0, y1 - fs - 4), w, fs + 4);
      g.fillStyle = "#fff"; g.fillText(label, x1 + 4, Math.max(fs, y1 - 4));
    });
  };
  img.src = p.url;
}
async function submitEnd() {
  const E = S.end, fd = new FormData(), w = {};
  document.querySelectorAll("[data-w]").forEach((i) => (w[i.dataset.w] = parseFloat(i.value) || 0));
  fd.append("weights", JSON.stringify(w));
  if (E.qr) fd.append("worker_qr", E.qr);
  E.photos.forEach((p) => fd.append("photos", p.file));
  try { E.result = await api(`/collab/${pid()}/missions/${E.mission.mission_id}/end`, { method: "POST", body: fd }); render(); }
  catch (e) { fail(e); }
}
async function cashPaid() {
  const E = S.end;
  try { E.cash = await post(`/collab/${pid()}/missions/${E.mission.mission_id}/cash-paid`); E.check = E.cash.escrow; render(); pollCheck(); }
  catch (e) { fail(e); }
}
function pollCheck() {
  const E = S.end; clearInterval(E.poll);
  E.poll = setInterval(async () => {
    const p = await api(`/collab/${pid()}/payments`).catch(() => null);
    const row = p && p.rows.find((r) => r.mission_id === E.mission.mission_id);
    if (row && row.worker_answer) { E.check = row; clearInterval(E.poll); if (S.page === "end") render(); }
  }, 3000);
}
async function simulateAnswer(yes) {
  const E = S.end;
  try { const r = await post(`/collab/missions/${E.mission.mission_id}/payment-check`, { received: yes, via: "keypad" }); E.check = r.escrow; clearInterval(E.poll); render(); }
  catch (e) { fail(e); }
}

// ---------------------------------------------------------------- boot
async function boot() {
  S.i18n = await (await fetch("i18n.json")).json();
  S.lang = QS.get("lang") || localStorage.getItem("rm_lang") || "fr";
  S.profiles = await api("/collab/profiles");
  const want = QS.get("profile") || localStorage.getItem("rm_profile");
  S.profile = S.profiles.find((p) => p.id === want) || S.profiles.find((p) => p.is_default) || S.profiles[0];
  $("#nav").onclick = (e) => { const b = e.target.closest("[data-page]"); if (b) navTo(b.dataset.page); };
  document.querySelector(".langs").onclick = (e) => { const b = e.target.closest("[data-lang]"); if (b) { S.lang = b.dataset.lang; localStorage.setItem("rm_lang", S.lang); render(); } };
  $("#profile").onchange = (e) => {
    S.profile = S.profiles.find((p) => p.id === e.target.value); localStorage.setItem("rm_profile", S.profile.id);
    S.choice = null; S.reco = null; S.hist = null;
    S.create = { kind: null, text: "", parsed: null, est: null, paid: null, form: {} };
    S.end = { mission: null, photos: [], result: null, cash: null, check: null, qr: "" }; render();
  };
  window.addEventListener("hashchange", render);
  render();
}
// automation hooks (headless screenshots / demo rehearsal); same functions the buttons call
window.ReMedina = { S, render, navTo, selectMission, addPhotoFromUrl, submitEnd, cashPaid, simulateAnswer, aiRead, publish,
  setText: (s) => { S.create.text = s; $("#ctext") && ($("#ctext").value = s); } };
boot().catch((e) => { document.getElementById("main").innerHTML = `<div class="card"><b>API unreachable</b><p>${esc(e.message)}</p><p class="muted">Start the backend: uvicorn app.main:app --app-dir backend --port 8000, then open http://localhost:8000/dashboard/index.html</p></div>`; });
