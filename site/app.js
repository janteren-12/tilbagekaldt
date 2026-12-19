// Tilbagekaldt.nu – søgning og filtre. Ingen cookies, ingen sporing, intet framework.
"use strict";

const KATEGORIER = ["Mad og drikke", "Legetøj og børn", "Elektronik", "Bolig og have", "Tøj", "Transport", "Fyrværkeri", "Andet"];
const AARSAGER = ["Bakterier og skimmel", "Allergener", "Fremmedlegemer", "Kemi og giftstoffer", "Brand og stød", "Kvælning og skader", "Andet", "Ikke oplyst"];
const PAGE_SIZE = 30;
const FIELDS = ["q", "kategori", "butik", "aarsag", "periode"];
// Køretøjer udgør størstedelen af sagerne. De vises kun, når man vælger
// kategorien eller søger, så mad, legetøj osv. ikke drukner.
const SKJULT_KATEGORI = "Transport";

const $ = (id) => document.getElementById(id);
let ALL = [];
let shown = PAGE_SIZE;
let hiddenCount = 0;
let lastResult = [];

// ---------- hjælpere

/** Opretter et element sikkert (al tekst sættes som tekst, aldrig som HTML). */
function h(tag, attrs, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "class") el.className = v;
    else if (k === "text") el.textContent = v;
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const c of children.flat()) {
    if (c === null || c === undefined || c === false) continue;
    el.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return el;
}

// Kun almindelige https-adresser bliver til links. Alt andet vises som tekst.
const safeUrl = (u) => { try { return new URL(u).protocol === "https:" ? u : null; } catch { return null; } };
const norm = (s) => (s || "").toLowerCase().normalize("NFC");
const digits = (s) => (s || "").replace(/\D/g, "");
const sortKey = (r) => r.sortering || r.dato || "";

function formatDate(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  return d.toLocaleDateString("da-DK", { day: "numeric", month: "long", year: "numeric" });
}

function daysAgo(isoDate) {
  const d = new Date(isoDate + "T00:00:00");
  return (Date.now() - d.getTime()) / 86400000;
}

// ---------- data

function prepare(r) {
  const varer = r.varer || [];
  const text = [r.titel, r.virksomhed, ...varer.flatMap((v) => [v.navn, v.maerke, v.stregkode, v.varenummer])]
    .filter(Boolean).join(" ¦ ");
  r._text = norm(text);
  r._digits = varer.map((v) => digits(v.stregkode)).filter(Boolean).join(" ") + " " +
    varer.map((v) => digits(v.varenummer)).filter(Boolean).join(" ");
  return r;
}

async function load() {
  try {
    const [rec, status] = await Promise.all([
      fetch("data/recalls.json", { cache: "no-cache" }).then((x) => { if (!x.ok) throw new Error(x.status); return x.json(); }),
      fetch("data/status.json", { cache: "no-cache" }).then((x) => (x.ok ? x.json() : {})).catch(() => ({})),
    ]);
    ALL = rec.tilbagekaldelser.map(prepare).sort((a, b) => sortKey(b).localeCompare(sortKey(a)));
    renderSources(status);
    buildOptions();
    readUrl();
    update(false);
  } catch (e) {
    $("antal").textContent = "Data kunne ikke hentes. Prøv at genindlæse siden.";
    console.error(e);
  }
}

// ---------- filtre

function buildOptions() {
  const count = (fn) => {
    const m = new Map();
    for (const r of ALL) for (const v of fn(r)) m.set(v, (m.get(v) || 0) + 1);
    return m;
  };
  const fill = (sel, values, counts) => {
    for (const v of values) {
      if (!counts.get(v)) continue;
      sel.append(h("option", { value: v }, `${v} (${counts.get(v)})`));
    }
  };
  fill($("kategori"), KATEGORIER, count((r) => [r.kategori]));
  fill($("aarsag"), AARSAGER, count((r) => [r.aarsag]));
  const b = count((r) => r.butikker || []);
  fill($("butik"), [...b.keys()].sort((x, y) => x.localeCompare(y, "da")), b);
}

function state() {
  return Object.fromEntries(FIELDS.map((f) => [f, $(f).value.trim()]));
}

function readUrl() {
  const p = new URLSearchParams(location.search);
  for (const f of FIELDS) {
    const v = p.get(f);
    if (v === null) continue;
    const el = $(f);
    if (el.tagName === "SELECT" && ![...el.options].some((o) => o.value === v)) continue;
    el.value = v;
  }
}

function writeUrl(s) {
  const p = new URLSearchParams();
  for (const f of FIELDS) if (s[f]) p.set(f, s[f]);
  const q = p.toString();
  history.replaceState(null, "", q ? `?${q}` : location.pathname);
}

function matches(r, s, terms) {
  if (s.kategori && r.kategori !== s.kategori) return false;
  if (s.aarsag && r.aarsag !== s.aarsag) return false;
  if (s.butik && !(r.butikker || []).includes(s.butik)) return false;
  if (s.periode && daysAgo(sortKey(r)) > Number(s.periode)) return false;
  for (const t of terms) {
    const d = digits(t);
    const isNumber = d.length >= 4 && d.length === t.replace(/\s/g, "").length;
    if (isNumber ? !r._digits.includes(d) : !r._text.includes(t)) return false;
  }
  return true;
}

function update(resetPaging = true) {
  const s = state();
  writeUrl(s);
  const q = norm(s.q);
  // Et tal med mellemrum (fx "5 701234 567890") behandles som én stregkode.
  const terms = /^[\d\s]+$/.test(q) ? [q.replace(/\s/g, "")] : q.split(/\s+/).filter(Boolean);
  lastResult = ALL.filter((r) => matches(r, s, terms));
  hiddenCount = 0;
  if (!s.kategori && !terms.length) {
    const before = lastResult.length;
    lastResult = lastResult.filter((r) => r.kategori !== SKJULT_KATEGORI);
    hiddenCount = before - lastResult.length;
  }
  if (resetPaging) shown = PAGE_SIZE;
  render();
}

// ---------- visning

function render() {
  const list = $("liste");
  list.replaceChildren(...lastResult.slice(0, shown).map(card));
  const n = lastResult.length;
  const filtered = Object.values(state()).some(Boolean);
  $("antal").textContent = n === 0
    ? "0 tilbagekaldelser"
    : `${n} ${n === 1 ? "tilbagekaldelse" : "tilbagekaldelser"}${filtered ? ` (af ${ALL.length})` : ""}, nyeste først`;
  $("ingen").hidden = n !== 0 || hiddenCount > 0;
  $("skjult").hidden = hiddenCount === 0;
  $("skjult-tekst").textContent = `${hiddenCount} tilbagekaldte køretøjer (biler, motorcykler m.m.) er skjult her.`;
  $("flere").hidden = n <= shown;
  $("flere").textContent = `Vis flere (${Math.min(PAGE_SIZE, n - shown)} mere)`;
}

function headline(r) {
  const names = [...new Set((r.varer || []).map((v) => v.navn).filter(Boolean))];
  if (!names.length) return r.titel;
  return names.length === 1 ? names[0] : `${names[0]} og ${names.length - 1} ${names.length === 2 ? "anden vare" : "andre varer"}`;
}

function card(r, idx) {
  const id = `d-${r.id}`;
  const butik = (r.butikker || []).length ? r.butikker.join(", ") : "Ikke oplyst – se kilden";
  const toggle = h("button", { type: "button", class: "toggle", "aria-expanded": "false", "aria-controls": id }, "Vis stregkode, batch og kilde");
  const details = h("div", { class: "details", id, hidden: true });
  toggle.addEventListener("click", () => {
    const open = toggle.getAttribute("aria-expanded") === "true";
    if (!open && !details.childElementCount) details.append(...detailsContent(r));
    toggle.setAttribute("aria-expanded", String(!open));
    details.hidden = open;
  });

  return h("li", {},
    h("article", { class: "card", "aria-labelledby": `t-${r.id}` },
      h("h2", { id: `t-${r.id}` }, headline(r)),
      h("p", { class: "title" }, r.titel),
      h("div", { class: "badges" },
        r.annulleret ? h("span", { class: "badge cancel" }, "Annulleret af kilden") : null,
        h("span", { class: "badge" }, r.aarsag),
        h("span", { class: "badge" }, r.kategori)),
      h("dl", { class: "meta" },
        h("div", {}, h("dt", {}, "Dato:"), h("dd", {}, r.dato_visning || formatDate(r.dato))),
        h("div", {}, h("dt", {}, "Butik:"), h("dd", {}, butik)),
        h("div", {}, h("dt", {}, "Ifølge:"), h("dd", {}, (r.kilder || []).map((k) => k.navn).join(" og ") || "Ukendt kilde"))),
      r.dato_note ? h("p", { class: "hint" }, r.dato_note) : null,
      h("p", { class: "advice" }, h("strong", {}, "Hvad skal du gøre?"), r.raad || "Se kilden."),
      toggle,
      details));
}

function detailsContent(r) {
  const out = [];
  const rows = (v) => [
    ["Mærke", v.maerke], ["Stregkode", v.stregkode, true], ["Størrelse", v.stoerrelse],
    ["Batch / lot", v.batch, true], ["Holdbarhed", v.holdbarhed], ["Varenummer", v.varenummer, true],
  ].filter(([, val]) => val);

  if ((r.varer || []).length) {
    out.push(h("h3", {}, r.varer.length === 1 ? "Varen" : `Varerne (${r.varer.length})`));
    out.push(h("ul", { class: "items" }, r.varer.map((v) =>
      h("li", {},
        h("span", { class: "name" }, v.navn || "Navn ikke oplyst"),
        rows(v).length ? h("dl", {}, rows(v).flatMap(([k, val, mono]) => [h("dt", {}, k), h("dd", { class: mono ? "code" : null }, val)])) : null))));
  }
  if (r.risiko) out.push(h("h3", {}, "Hvorfor"), h("p", {}, r.risiko));
  if (r.solgt_i) out.push(h("h3", {}, "Solgt i"), h("p", {}, r.solgt_i));
  if (r.virksomhed) out.push(h("h3", {}, "Virksomhed"), h("p", {}, r.virksomhed));
  out.push(h("h3", {}, (r.kilder || []).length > 1 ? "Kilder" : "Kilde"));
  out.push(h("ul", {}, (r.kilder || []).map((k) => safeUrl(k.url)
    ? h("li", {}, h("a", { href: safeUrl(k.url), target: "_blank", rel: "noopener noreferrer" }, `Læs hele sagen hos ${k.navn}`), " (åbner i nyt vindue)")
    : h("li", {}, k.navn))));
  if (r.hentet) out.push(h("p", { class: "hint" }, `Hentet ${formatDate(r.hentet)}.`));
  return out;
}

function renderSources(status) {
  const ul = $("kilder");
  const entries = Object.values(status || {});
  if (!entries.length) { ul.append(h("li", {}, "Ingen statusoplysninger.")); return; }
  for (const s of entries) {
    const stale = s.sidst_ok && (Date.now() - new Date(s.sidst_ok)) / 86400000 > 2;
    const bad = !s.ok || stale;
    ul.append(h("li", {},
      h("strong", {}, s.navn),
      h("span", { class: bad ? "status-bad" : "status-ok" }, bad ? "⚠ Fejler lige nu" : "✓ Virker"),
      h("span", {}, s.sidst_ok ? `Sidst opdateret ${formatDate(s.sidst_ok)}` : "Endnu ikke hentet"),
      bad ? h("span", { class: "hint" }, "Vi viser de senest hentede data fra denne kilde.") : null));
  }
}

// ---------- hændelser

let timer;
$("q").addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(update, 200); });
for (const f of ["kategori", "butik", "aarsag", "periode"]) $(f).addEventListener("change", () => update());
$("nulstil").addEventListener("click", () => {
  for (const f of FIELDS) $(f).value = "";
  update();
  $("q").focus();
});
$("vis-koeretoejer").addEventListener("click", () => {
  $("kategori").value = SKJULT_KATEGORI;
  update();
  $("antal").focus();
});
$("flere").addEventListener("click", () => {
  const first = shown;
  shown += PAGE_SIZE;
  render();
  const next = $("liste").children[first];
  if (next) { next.querySelector("h2").setAttribute("tabindex", "-1"); next.querySelector("h2").focus(); }
});

load();
