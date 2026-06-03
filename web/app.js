/* app.js — ideas.ofancientrome.org (lapidary)
 *
 * Two registers cut into one travertine wall: INVENTIONS & IDEAS (carved relief
 * plaques, grouped by domain) and THE MINDS (busts in arched niches, grouped by
 * period). Both hang on a single Kingdom -> Republic -> Empire timeline frieze.
 * An idea's panel links to whoever devised it; a mind's panel lists what they
 * made and — where the life is recorded fully enough — opens a speaking avatar
 * (chat.js). A porphyry slab closes the wall at 476, pointing on to
 * ideas.ofthepast.org.
 *
 * Loads data/manifest.json + data/innovations.json + data/minds.json, lazy-loads
 * per-node detail. Relative paths only, so the custom domain and any /staging/
 * subpath both work.
 */

const PERIODS = ["kingdom", "republic", "empire"];
const PERIOD_LABEL = { kingdom: "The Kingdom", republic: "The Republic", empire: "The Empire" };
// Historical bounds of each period — the frieze always shows all three.
const PERIOD_SPAN = { kingdom: [-753, -509], republic: [-509, -27], empire: [-27, 476] };
const TIMELINE = [-753, 476];

const DOMAINS = ["engineering", "military", "law", "science", "daily", "letters"];
const DOMAIN_LABEL = {
  engineering: "Engineering & Construction",
  military: "Arms & War",
  law: "Law & Government",
  science: "Science & Medicine",
  daily: "Daily Life & Knowledge",
  letters: "Letters & Ideas",
};
const FIELD_LABEL = {
  engineering: "Engineering", medicine: "Medicine", mathematics: "Mathematics & Astronomy",
  natural: "Natural Science", law: "Law", philosophy: "Philosophy", history: "History",
  letters: "Letters",
};

const REG = {
  innovations: {
    facet: "domain", order: DOMAINS, label: DOMAIN_LABEL,
    facetTitle: "Domains",
    title: "The Works of Rome",
  },
  minds: {
    facet: "period", order: PERIODS, label: PERIOD_LABEL,
    facetTitle: "Periods",
    title: "The Roman Mind",
  },
};

const state = {
  manifest: null,
  data: { innovations: [], minds: [] },
  byId: { innovations: {}, minds: {} },
  detailCache: {},
  register: "innovations",
  active: { innovations: new Set(DOMAINS), minds: new Set(PERIODS) },
  query: "",
  current: null,
};

/* ---------- helpers ---------- */
function fmtYear(y) {
  if (y === null || y === undefined) return null;
  return y < 0 ? `${-y} BC` : `AD ${y}`;
}
function fmtRange(a, b) {
  const fa = fmtYear(a), fb = fmtYear(b);
  if (fa && fb) return fa === fb ? fa : `${fa} – ${fb}`;
  return fa || fb || "—";
}
function toRoman(n) {
  if (!n || n < 1) return "";
  const m = [[1000, "M"], [900, "CM"], [500, "D"], [400, "CD"], [100, "C"], [90, "XC"],
             [50, "L"], [40, "XL"], [10, "X"], [9, "IX"], [5, "V"], [4, "IV"], [1, "I"]];
  let s = "";
  for (const [v, sym] of m) while (n >= v) { s += sym; n -= v; }
  return s;
}
function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
}
function esc(s) {
  return (s || "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
}
function slugSection(key) {
  return "sec-" + state.register + "-" + String(key).replace(/[^a-z0-9]+/gi, "-");
}
function groupKey(n) {
  return REG[state.register].facet === "domain" ? (n.domain || "letters") : (n.period || "empire");
}
function itemYearLabel(n) {
  if (n.kind === "mind") {
    if (n.birth_year || n.death_year) return fmtRange(n.birth_year, n.death_year);
    return fmtRange(n.display_from, n.display_to);
  }
  return n.display_year != null ? fmtYear(n.display_year) : (PERIOD_LABEL[n.period] ? PERIOD_LABEL[n.period].replace("The ", "") : "undated");
}

/* ---------- boot ---------- */
async function boot() {
  try {
    const [manifest, innovations, minds] = await Promise.all([
      fetch("data/manifest.json").then((r) => r.json()),
      fetch("data/innovations.json").then((r) => r.json()),
      fetch("data/minds.json").then((r) => r.json()),
    ]);
    state.manifest = manifest;
    state.data.innovations = innovations.slice().sort((a, b) => (a.order || 0) - (b.order || 0));
    state.data.minds = minds.slice().sort((a, b) => (a.order || 0) - (b.order || 0));
    state.data.innovations.forEach((n) => (state.byId.innovations[n.id] = n));
    state.data.minds.forEach((n) => (state.byId.minds[n.id] = n));
  } catch (e) {
    document.getElementById("roster").innerHTML =
      '<p class="empty-note">The record could not be loaded. Run the harvester to cut <code>data/</code>.</p>';
    return;
  }
  wireChrome();
  renderRibbon();
  const route = parseHash();
  if (route) setRegister(route.kind, true);
  renderAll();
  if (route) openDetail(route.kind, route.id);
}

function renderAll() {
  renderLede();
  renderFacets();
  renderJump();
  renderRoster();
  syncRegisterTabs();
}

/* ---------- register ---------- */
function setRegister(reg, silent) {
  if (!REG[reg]) return;
  state.register = reg;
  if (!silent) renderAll();
}
function syncRegisterTabs() {
  document.querySelectorAll(".reg-tab").forEach((t) => {
    const on = t.dataset.reg === state.register;
    t.classList.toggle("is-on", on);
    t.setAttribute("aria-selected", on ? "true" : "false");
  });
  document.body.dataset.register = state.register;
}

function items() {
  return state.data[state.register];
}

function renderLede() {
  const m = state.manifest, t = m.totals;
  const cfg = REG[state.register];
  document.getElementById("m-title").textContent = cfg.title;
  if (state.register === "innovations") {
    document.getElementById("m-lede").innerHTML =
      `<b>${t.innovations}</b> inventions, ideas and institutions of Rome — from concrete and ` +
      `the aqueduct to law and the calendar — placed from the founding kings to the fall of the West in <b>AD ${m.handoff.year}</b>.`;
  } else {
    document.getElementById("m-lede").innerHTML =
      `<b>${t.minds}</b> of the great thinkers, makers and writers of Rome — the philosophers, engineers, ` +
      `jurists and poets behind the ideas. <b>${t.chat_ready}</b> are recorded fully enough to speak with.`;
  }
}

/* ---------- facets (filter on the grouping axis) ---------- */
function counts() {
  const c = {};
  items().forEach((n) => { const k = groupKey(n); c[k] = (c[k] || 0) + 1; });
  return c;
}
function renderFacets() {
  const cfg = REG[state.register];
  document.getElementById("facet-title").textContent = cfg.facetTitle;
  const wrap = document.getElementById("facet-list");
  const c = counts();
  const active = state.active[state.register];
  wrap.innerHTML = "";
  cfg.order.forEach((key) => {
    if (!c[key]) return;
    const row = el("div", "facet-row");
    row.dataset.key = key;
    row.dataset.pigment = state.register === "minds" ? key : "";
    row.classList.toggle("is-off", !active.has(key));
    row.appendChild(el("span", "facet-tick"));
    row.appendChild(el("span", "facet-name", cfg.label[key] || key));
    row.appendChild(el("span", "facet-count", String(c[key])));
    row.addEventListener("click", () => toggleFacet(key));
    wrap.appendChild(row);
  });
  document.getElementById("facet-all").onclick = () => {
    state.active[state.register] = new Set(cfg.order);
    renderFacets(); renderJump(); renderRoster();
  };
}
function toggleFacet(key) {
  const cfg = REG[state.register];
  const active = state.active[state.register];
  const all = cfg.order.filter((k) => counts()[k]);
  if (active.has(key) && active.size >= all.length) {
    state.active[state.register] = new Set([key]);            // solo
  } else if (active.has(key)) {
    active.delete(key);
    if (active.size === 0) state.active[state.register] = new Set(all);
  } else {
    active.add(key);
  }
  renderFacets(); renderJump(); renderRoster();
}

/* ---------- jump TOC ---------- */
function visibleGroups() {
  const cfg = REG[state.register];
  const active = state.active[state.register];
  const present = counts();
  return cfg.order.filter((k) => present[k] && active.has(k));
}
function renderJump() {
  const cfg = REG[state.register];
  const nav = document.getElementById("jump-list");
  nav.innerHTML = "";
  const c = counts();
  visibleGroups().forEach((key) => {
    const link = el("a", "jump-link");
    link.dataset.pigment = state.register === "minds" ? key : "";
    const nm = el("span", "jl-name");
    nm.appendChild(el("span", undefined, (cfg.label[key] || key).replace(/^The /, "")));
    link.appendChild(nm);
    link.appendChild(el("span", "jl-count", String(c[key])));
    link.addEventListener("click", () => {
      const target = document.getElementById(slugSection(key));
      if (target) target.scrollIntoView({ behavior: "smooth", block: "start" });
    });
    nav.appendChild(link);
  });
}

/* ---------- ribbon ---------- */
function renderRibbon() {
  const track = document.getElementById("ribbon-track");
  const span = (TIMELINE[1] - TIMELINE[0]) || 1;
  track.innerHTML = "";
  PERIODS.forEach((p) => {
    const [lo, hi] = PERIOD_SPAN[p];
    const w = ((hi - lo) / span) * 100;
    const band = el("div", "ribbon-band", PERIOD_LABEL[p].replace("The ", ""));
    band.dataset.period = p;
    band.style.flexGrow = String(w);
    band.style.flexBasis = w + "%";
    band.title = `${PERIOD_LABEL[p]} · ${fmtRange(lo, hi)}`;
    band.addEventListener("click", () => {
      setRegister("minds");
      state.active.minds = new Set([p]);
      renderAll();
      const target = document.getElementById(slugSection(p));
      if (target) target.scrollIntoView({ behavior: "smooth", block: "start" });
    });
    track.appendChild(band);
  });
}

/* ---------- roster ---------- */
function matchQuery(n) {
  if (!state.query) return true;
  const hay = (n.name + " " + (n.wp_description || "")).toLowerCase();
  return hay.includes(state.query);
}

function mindNiche(n, i) {
  const niche = el("button", "niche");
  niche.type = "button";
  niche.dataset.id = n.id;
  niche.style.setProperty("--i", String(Math.min(i, 40)));
  const frame = el("div", "niche-frame");
  const portrait = el("div", "niche-portrait" + (n.thumbnail ? "" : " no-img"));
  if (n.thumbnail) portrait.style.setProperty("--bust", `url("${n.thumbnail}")`);
  else portrait.textContent = (n.name[0] || "·");
  if (n.field) portrait.appendChild(el("span", "niche-num", FIELD_LABEL[n.field] || ""));
  if (n.chat_ready) {
    const s = el("span", "niche-speak");
    s.title = "Speak with them";
    s.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 5h16v11H8l-4 4z"/></svg>';
    portrait.appendChild(s);
  }
  frame.appendChild(portrait);
  niche.appendChild(frame);
  const label = el("div", "niche-label");
  label.appendChild(el("span", "niche-name", n.name));
  label.appendChild(el("span", "niche-dates", itemYearLabel(n)));
  niche.appendChild(label);
  niche.addEventListener("click", () => openDetail("minds", n.id));
  return niche;
}

function innovationPlaque(n, i) {
  const card = el("button", "plaque");
  card.type = "button";
  card.dataset.id = n.id;
  card.dataset.pigment = n.period || "";
  card.style.setProperty("--i", String(Math.min(i, 40)));
  const fig = el("div", "plaque-fig" + (n.thumbnail ? "" : " no-img"));
  if (n.thumbnail) fig.style.setProperty("--img", `url("${n.thumbnail}")`);
  else fig.textContent = (n.name[0] || "·");
  fig.appendChild(el("span", "plaque-year", itemYearLabel(n)));
  card.appendChild(fig);
  const body = el("div", "plaque-body");
  body.appendChild(el("span", "plaque-name", n.name));
  if (n.wp_description) body.appendChild(el("span", "plaque-gloss", n.wp_description));
  if (n.inventor_ids && n.inventor_ids.length) {
    const by = state.byId.minds[n.inventor_ids[0]];
    if (by) body.appendChild(el("span", "plaque-by", "devised by " + by.name));
  }
  card.appendChild(body);
  card.addEventListener("click", () => openDetail("innovations", n.id));
  return card;
}

function renderRoster() {
  const root = document.getElementById("roster");
  root.innerHTML = "";
  const cfg = REG[state.register];
  const active = state.active[state.register];
  const list = items().filter((n) => active.has(groupKey(n)) && matchQuery(n));
  let shown = 0, reveal = 0;

  cfg.order.forEach((key) => {
    let inGroup = list.filter((n) => groupKey(n) === key);
    if (!inGroup.length) return;
    // chronological where dated, notable first among the undated
    inGroup = inGroup.slice().sort((a, b) => {
      const ay = a.kind === "mind" ? a.display_from : a.display_year;
      const by = b.kind === "mind" ? b.display_from : b.display_year;
      if (ay == null && by == null) return (a.order || 0) - (b.order || 0);
      if (ay == null) return 1;
      if (by == null) return -1;
      return ay - by;
    });

    const sec = el("div", "group");
    sec.id = slugSection(key);
    sec.dataset.pigment = state.register === "minds" ? key : "";
    const years = inGroup.flatMap((n) => n.kind === "mind" ? [n.display_from, n.display_to] : [n.display_year]).filter((y) => y != null);
    const meta = years.length ? `${inGroup.length} · ${fmtRange(Math.min(...years), Math.max(...years))}` : `${inGroup.length}`;
    const lintel = el("div", "lintel");
    lintel.innerHTML = `<h2>${esc(cfg.label[key] || key)}</h2><span class="lintel-meta">${meta}</span>`;
    sec.appendChild(lintel);

    const grid = el("div", state.register === "minds" ? "niches" : "plaques");
    inGroup.forEach((n) => {
      grid.appendChild(state.register === "minds" ? mindNiche(n, reveal++) : innovationPlaque(n, reveal++));
      shown++;
    });
    sec.appendChild(grid);
    root.appendChild(sec);
  });

  if (!shown) {
    root.appendChild(el("p", "empty-note", state.query
      ? `Nothing matches “${state.query}”.`
      : "Nothing in the selected sections."));
  } else if (!state.query) {
    root.appendChild(handoffEl());
  }
}

function handoffEl() {
  const h = state.manifest.handoff;
  const card = el("div", "handoff");
  card.innerHTML =
    `<h2>The Western Empire Falls — AD ${h.year}</h2>` +
    `<p>${esc(h.note)}</p>` +
    `<a class="handoff-cta" href="${h.url}" target="_blank" rel="noopener">` +
    `Continue with ${esc(h.label)} <svg viewBox="0 0 24 24" width="15" height="15" aria-hidden="true"><path d="M4 12h15M13 6l6 6-6 6" stroke="currentColor" stroke-width="2" fill="none" stroke-linecap="round" stroke-linejoin="round"/></svg></a>`;
  return card;
}

/* ---------- detail (stele) ---------- */
async function getDetail(kind, id) {
  const key = kind + "/" + id;
  if (state.detailCache[key]) return state.detailCache[key];
  const d = await fetch(`data/${kind}/${id}.json`).then((r) => r.json());
  state.detailCache[key] = d;
  return d;
}

async function openDetail(kind, id) {
  let r;
  try { r = await getDetail(kind, id); } catch (e) { return; }
  state.current = r;
  const drawer = document.getElementById("detail");
  drawer.dataset.pigment = (kind === "minds" ? r.period : r.period) || "empire";
  drawer.dataset.kind = kind;
  document.getElementById("detail-body").innerHTML =
    kind === "minds" ? renderMindDetail(r) : renderInnovationDetail(r);
  wireDetail(r, kind);
  drawer.classList.add("open");
  drawer.setAttribute("aria-hidden", "false");
  const scrim = document.getElementById("scrim");
  scrim.hidden = false;
  requestAnimationFrame(() => scrim.classList.add("show"));
  drawer.scrollTop = 0;
  history.replaceState(null, "", "#" + kind + "/" + id);
}

function closeDetail() {
  const drawer = document.getElementById("detail");
  drawer.classList.remove("open");
  drawer.setAttribute("aria-hidden", "true");
  const scrim = document.getElementById("scrim");
  scrim.classList.remove("show");
  setTimeout(() => (scrim.hidden = true), 240);
  state.current = null;
  history.replaceState(null, "", "#");
}

function bioParas(extract) {
  return esc(extract).split(/\n+/).filter(Boolean).map((p) => `<p>${p}</p>`).join("");
}
function factsBlock(facts) {
  facts = facts.filter(([, v]) => v);
  return facts.length
    ? `<div class="d-section"><dl class="d-facts">${facts.map(([k, v]) => `<dt>${k}</dt><dd>${v}</dd>`).join("")}</dl></div>`
    : "";
}
function relBlock(label, kind, ids) {
  const got = (ids || []).map((id) => state.byId[kind][id]).filter(Boolean);
  if (!got.length) return "";
  const chips = got.map((n) =>
    `<button class="rel-chip" data-kind="${kind}" data-id="${esc(n.id)}">${esc(n.name)}` +
    `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 12h13M11 6l6 6-6 6" stroke="currentColor" stroke-width="2" fill="none" stroke-linecap="round" stroke-linejoin="round"/></svg></button>`).join("");
  return `<div class="d-section"><p class="d-section-label">${label}</p><div class="d-rels">${chips}</div></div>`;
}
function linkBtn(href, label) {
  return `<a class="d-link" href="${href}" target="_blank" rel="noopener">${label}
    <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 17 L17 7 M9 7h8v8" stroke="currentColor" stroke-width="2" fill="none" stroke-linecap="round" stroke-linejoin="round"/></svg></a>`;
}
function heroEl(r) {
  const img = r.image || r.thumbnail;
  return img
    ? `<img class="d-portrait" src="${img}" alt="${esc(r.name)}" loading="lazy"/>`
    : `<div class="d-portrait no-img">${esc(r.name[0] || "·")}</div>`;
}
function linksRow(r, sourceNote) {
  const links = [];
  if (r.wikipedia_url) links.push(linkBtn(r.wikipedia_url, "Wikipedia"));
  if (r.wikidata_url) links.push(linkBtn(r.wikidata_url, "Wikidata"));
  return `<div class="d-section"><div class="d-actions">${links.join("")}</div>
    <p class="d-source-note">${sourceNote}</p></div>`;
}

function renderMindDetail(r) {
  const aka = r.wd_label && r.wd_label !== r.name ? `<p class="d-aka">also known as ${esc(r.wd_label)}</p>` : "";
  const fl = (r.floruit && r.floruit.length) ? fmtRange(r.floruit[0], r.floruit[r.floruit.length - 1]) : null;
  const facts = factsBlock([
    ["Lived", fmtRange(r.birth_year, r.death_year) !== "—" ? fmtRange(r.birth_year, r.death_year) : null],
    ["Active", (!r.birth_year && !r.death_year) ? fl : null],
    ["Field", FIELD_LABEL[r.field] || null],
    ["Known as", (r.occupations || []).slice(0, 4).map(esc).join(", ") || null],
    ["Born at", esc(r.birthplace || "")],
    ["Died at", esc(r.deathplace || "")],
  ]);
  const speak = r.chat_ready
    ? `<div class="d-section"><button class="speak-btn" id="speak-btn">
         <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 5h16v11H8l-4 4z"/></svg>
         Speak with ${esc(r.name)}</button></div>`
    : "";
  const bio = r.extract ? `<div class="d-section"><div class="d-bio">${bioParas(r.extract)}</div></div>` : "";
  const made = relBlock("Ideas &amp; works", "innovations", r.invented_ids);
  return (
    `<div class="d-hero">${heroEl(r)}</div>` +
    `<div class="d-titleblock">` +
    `<span class="d-eyebrow">${esc(FIELD_LABEL[r.field] || "Mind")}<span class="d-cat"> · ${esc(PERIOD_LABEL[r.period] || "")}</span></span>` +
    `<h1 class="d-name">${esc(r.name)}</h1>${aka}` +
    `<p class="d-dates">${esc(r.wp_description || itemYearLabel(r))}</p>` +
    `</div>` +
    facts + speak + bio + made +
    linksRow(r, "Biography &amp; portrait via Wikipedia / Wikimedia Commons; facts via Wikidata.")
  );
}

function renderInnovationDetail(r) {
  const facts = factsBlock([
    ["First appears", r.display_year != null ? fmtYear(r.display_year) : null],
    ["Domain", DOMAIN_LABEL[r.domain] || null],
    ["Kind", (r.types || [])[0] ? esc(r.types[0]) : null],
    ["Origin", esc(r.origin || "")],
  ]);
  const by = relBlock("Devised by", "minds", r.inventor_ids);
  const bio = r.extract ? `<div class="d-section"><div class="d-bio">${bioParas(r.extract)}</div></div>`
    : (r.wp_description ? `<div class="d-section"><div class="d-bio"><p>${esc(r.wp_description)}.</p></div></div>` : "");
  return (
    `<div class="d-hero">${heroEl(r)}</div>` +
    `<div class="d-titleblock">` +
    `<span class="d-eyebrow">${esc(DOMAIN_LABEL[r.domain] || "Innovation")}` +
    `${r.period ? `<span class="d-cat"> · ${esc(PERIOD_LABEL[r.period])}</span>` : ""}</span>` +
    `<h1 class="d-name">${esc(r.name)}</h1>` +
    `<p class="d-dates">${esc(r.wp_description || itemYearLabel(r))}</p>` +
    `</div>` +
    facts + bio + by +
    linksRow(r, "Description &amp; image via Wikipedia / Wikimedia Commons; facts via Wikidata.")
  );
}

function wireDetail(r, kind) {
  const sb = document.getElementById("speak-btn");
  if (sb) sb.addEventListener("click", () => window.IdeasChat.open(r));
  document.querySelectorAll(".rel-chip").forEach((b) => {
    b.addEventListener("click", () => {
      const k = b.dataset.kind, id = b.dataset.id;
      const reg = k === "minds" ? "minds" : "innovations";
      if (state.register !== reg) { setRegister(reg); }
      openDetail(k, id);
    });
  });
}

/* ---------- chrome ---------- */
function parseHash() {
  const h = location.hash.replace(/^#/, "");
  const [kind, id] = h.split("/");
  if ((kind === "minds" || kind === "innovations") && id && state.byId[kind][id]) {
    return { kind, id };
  }
  return null;
}

function wireChrome() {
  document.querySelectorAll(".reg-tab").forEach((t) =>
    t.addEventListener("click", () => setRegister(t.dataset.reg)));
  document.getElementById("detail-close").addEventListener("click", closeDetail);
  document.getElementById("scrim").addEventListener("click", closeDetail);
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && state.current) closeDetail();
  });

  const search = document.getElementById("search");
  let t;
  search.addEventListener("input", () => {
    clearTimeout(t);
    t = setTimeout(() => {
      state.query = search.value.trim().toLowerCase();
      renderRoster();
    }, 120);
  });

  document.getElementById("theme-toggle").addEventListener("click", () => {
    const cur = document.documentElement.getAttribute("data-theme") === "dark" ? "dark" : "light";
    const next = cur === "dark" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", next);
    try { localStorage.setItem("ideas-theme", next); } catch (e) {}
  });
}

boot();
