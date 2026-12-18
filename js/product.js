// The product page: dupes, ingredients, what reviewers say, similar products.

import {
  $, esc, money, prefs, savePrefs, state, loadProduct, thumb, productActions, productRow,
  tierText, avoidHits, avoidLabel, needLabel, SKINS, WHO, KIND_EMOJI, NEED_EMOJI,
} from "./core.js";
import { ready, ingredientListHTML, summaryHTML } from "./ingredients.js";

const CHECK_NAMES = {
  overlap: "Ingredient overlap",
  order: "Ingredient order",
  actives: "Key actives",
  formulation: "Texture & format",
  intended_use: "What it's for",
};
const CHECK_ICON = { pass: "✅", partial: "🟡", fail: "❌", unknown: "❔" };
const VERDICT_TEXT = {
  better: "👍 better than similar",
  worse: "👎 worse than similar",
  typical: "😐 typical",
  few: "🤷 too few reviews",
};
const MATCH = {
  dupe: ["near twin", "✅", "Same key ingredients in a similar order. As close as an ingredient list can tell."],
  close: ["close match", "🫧", "Same idea, a few differences in the formula or texture. Check the report card."],
  similar: ["similar vibe", "🌿", "Cheaper and shares a good part of the formula, but it's not a true dupe. The reason is under each one."],
};

const view = { tab: "dupes", quoteAspect: null, matchFilter: "all" };

export async function renderProduct(root, id, tab) {
  if (tab) view.tab = tab;
  if (!state.cache.has(id)) root.innerHTML = `<div class="card loading">loading the tea… 🫖</div>`;
  let p;
  try {
    p = await loadProduct(id);
  } catch {
    root.innerHTML = `<div class="card empty"><div class="big">🥲</div><p>Couldn't find that product.</p></div>`;
    return;
  }
  if (view.lastId !== id) {
    view.quoteAspect = null;
    view.lastId = id;
    if (!tab) view.tab = "dupes";
  }
  const row = state.byId.get(id);
  const hits = avoidHits(row);
  const tabs = [
    ["dupes", `💸 cheaper dupes${p.dupes.length ? ` <span class="count">${p.dupes.length}</span>` : ""}`],
    ["ingredients", "🧪 ingredients"],
    ["reviews", "🫖 reviews"],
    ["similar", "🔁 similar"],
  ];
  const facts = [
    ["price", p.price != null ? money(p.price) : p.tier ? `${tierText(p.tier)}*` : "?", "pink"],
    p.size ? ["size", esc(p.size.length > 22 ? p.size.slice(0, 21) + "…" : p.size)] : null,
    p.perUnit != null ? [`per ${p.unit === "ml" ? "ml" : "item"}`, `$${p.perUnit.toFixed(2)}`] : null,
    p.rating != null ? ["rating", `${p.rating.toFixed(1)} ★`] : null,
    p.reviews ? ["reviews", p.reviews.toLocaleString()] : null,
  ].filter(Boolean);
  root.innerHTML = `
    <div class="card hero">
      <div class="hero-top">
        ${thumb(row, 128)}
        <div class="hero-text">
          <div class="brand">${esc(p.brand)}</div>
          <h1>${esc(p.name)}</h1>
          <div class="chips">
            <span class="kchip">${KIND_EMOJI[p.kind] || ""} ${esc(p.kind)}</span>
            ${p.needs.map((n) => `<span class="kchip soft">${NEED_EMOJI[n] || ""} ${esc(needLabel(n).toLowerCase())}</span>`).join("")}
          </div>
        </div>
      </div>
      <div class="facts">${facts.map(([k, v, c]) => `<div class="fact ${c || ""}"><small>${k}</small><b>${v}</b></div>`).join("")}</div>
      ${p.price == null && p.tier ? `<p class="muted small">* typical price for ${esc(p.brand)} (${esc(p.tierSource || "estimate")}), not this exact product. Tap “check price” for today's price.</p>` : ""}
      ${productActions(row)}
      ${p.cautions.length ? `<div class="warn" role="note"><span class="ico">⚠️</span><span>Heads up, this contains: ${esc(p.cautions.join(", "))}. If your skin is sensitive, patch test first.</span></div>` : ""}
      ${hits.length ? `<div class="warn bad" role="note"><span class="ico">🚫</span><span>On your avoid list: ${esc(hits.map(avoidLabel).join(", "))}</span></div>` : ""}
    </div>
    <div class="tabs" role="tablist">${tabs
      .map(([k, label]) => `<button class="tab" role="tab" data-tab="${k}" aria-selected="${view.tab === k}">${label}</button>`)
      .join("")}</div>
    <div id="panel" class="panel" role="tabpanel"></div>`;
  root.querySelector(".tabs").addEventListener("click", (e) => {
    const b = e.target.closest("button[data-tab]");
    if (!b) return;
    view.tab = b.dataset.tab;
    root.querySelectorAll(".tab").forEach((t) => t.setAttribute("aria-selected", t.dataset.tab === view.tab));
    renderPanel(p);
  });
  renderPanel(p);
}

export function rerenderPanel() {
  const p = state.cache.get(view.lastId);
  if (p && $("#panel")) renderPanel(p);
}

async function renderPanel(p) {
  const panel = $("#panel");
  if (view.tab === "dupes") panel.innerHTML = dupesHTML(p);
  else if (view.tab === "ingredients") {
    const R = await ready();
    panel.innerHTML = `<div class="card"><h2>what's inside</h2>
        <p class="muted small">In label order: the first ingredients are the most concentrated. Roles are general: the label doesn't say how much of each is in there.</p>
        ${summaryHTML(p.ingredients, R)}
        ${ingredientListHTML(p.ingredients, R)}
      </div>`;
  } else if (view.tab === "reviews") panel.innerHTML = teaHTML(p);
  else panel.innerHTML = similarHTML(p);
  wirePanel(p);
}

// ---------- dupes ----------
function dupesHTML(p) {
  if (!p.dupeSearch) {
    return `<div class="card empty"><div class="big">🙈</div><p><b>We can't dupe-search this one</b> (${esc(p.whyNoSearch)}).</p></div>`;
  }
  if (!p.dupes.length) {
    let why;
    if (p.tier === 1) why = `<div class="big">🎉</div><p><b>This is already a budget pick.</b><br>Nothing cheaper does the same job. Here are similar formulas at any price:</p>`;
    else if (!p.tier) why = `<div class="big">🤔</div><p><b>We don't know ${esc(p.brand)}'s prices</b>, so we can't say what's cheaper.<br>Here are products with similar formulas:</p>`;
    else why = `<div class="big">🥲</div><p><b>No cheaper lookalike passed the checks.</b><br>Cheaper options either drop a key active, add an irritant, or the formula is too different. Similar formulas at any price:</p>`;
    return `<div class="card empty">${why}</div>${similarHTML(p, true)}`;
  }
  const levels = ["dupe", "close", "similar"].filter((m) => p.dupes.some((d) => d.match === m));
  const filters = `<div class="seg" role="radiogroup" aria-label="which matches">
      ${[["all", "all"], ...levels.map((m) => [m, MATCH[m][0] + "s"])]
        .map(([k, l]) => `<button role="radio" data-mf="${k}" aria-checked="${view.matchFilter === k}">${l}</button>`)
        .join("")}</div>`;
  const shown = levels.filter((m) => view.matchFilter === "all" || view.matchFilter === m);
  if (!shown.length) view.matchFilter = "all";
  const groups = (shown.length ? shown : levels)
    .map((m) => {
      const list = sortAvoid(p.dupes.filter((d) => d.match === m));
      return `<h3 class="group-h">${MATCH[m][1]} ${MATCH[m][0]}s <span class="muted small">${MATCH[m][2]}</span></h3>
        ${list.map((d) => dupeCard(p, d)).join("")}`;
    })
    .join("");
  return `<div class="card controls">${filters}<span class="muted small">Prices: Sephora (March 2023) where we have them, otherwise the brand's typical price range.</span></div>${groups}`;
}

function sortAvoid(list) {
  // products with something on your avoid list go last
  const bad = (d) => (state.byId.get(d.id) ? avoidHits(state.byId.get(d.id)).length : 0);
  return [...list].sort((a, b) => bad(a) - bad(b));
}

function saveBubble(p, d) {
  if (d.basis === "exact" && d.savings != null) {
    return `<div class="save"><b>${Math.round(d.savings)}%</b><small>cheaper per ${p.unit === "ml" ? "ml" : "item"}</small></div>`;
  }
  return `<div class="save tier"><b>${tierText(d.tier)}</b><small>vs ${tierText(p.tier)} · est.</small></div>`;
}

function dupeCard(p, d) {
  const row = state.byId.get(d.id) || { id: d.id, brand: d.brand, name: d.name, kind: p.kind, avoid: [] };
  const hits = avoidHits(row);
  const checks = d.checks
    .map((c) => `<li><span class="ci" title="${c.s}">${CHECK_ICON[c.s]}</span><span><b>${CHECK_NAMES[c.k]}</b><span class="why">${esc(c.why)}</span></span></li>`)
    .join("");
  const actives = d.checks.find((c) => c.k === "actives");
  const reason = d.match === "similar" ? `<p class="reason">🌿 not a true dupe: ${esc(actives.s === "fail" ? actives.why : d.checks.find((c) => c.s === "fail")?.why || "the formulas differ more")}</p>` : "";
  return `<article class="card dcard ${hits.length ? "dim" : ""}">
    <div class="dupe-top">
      <a class="dlink" href="#/p/${encodeURIComponent(d.id)}">${thumb(row, 84)}
        <span><span class="brand-sm">${esc(d.brand)}</span><span class="dupe-name">${esc(d.name)}</span>
        <span class="dupe-sub">${d.price != null ? `${money(d.price)}${d.size ? ` for ${esc(d.size)}` : ""}` : `${tierText(d.tier)} · typical brand price`}${row.rating != null ? ` · ${row.rating.toFixed(1)}★` : ""}</span></span>
      </a>
      ${saveBubble(p, d)}
    </div>
    ${reason}
    ${d.adds.length ? `<div class="warn"><span class="ico">⚠️</span><span>This one adds: ${esc(d.adds.join(", "))}</span></div>` : ""}
    ${hits.length ? `<div class="warn bad"><span class="ico">🚫</span><span>On your avoid list: ${esc(hits.map(avoidLabel).join(", "))}</span></div>` : ""}
    ${d.notes.length ? `<div class="info-row">${d.notes.map((x) => `<span class="tag">ℹ️ ${esc(x)}</span>`).join("")}</div>` : ""}
    ${productActions(row, { compareWith: p.id })}
    <details class="more"><summary>report card (${d.checks.filter((c) => c.s === "pass").length}/5 pass)</summary><ul class="checks">${checks}</ul></details>
    ${d.reviews && p.tea ? `<details class="more"><summary>what ${WHO[prefs.skin]} say about each</summary>${reviewCompare(p, d)}</details>` : ""}
  </article>`;
}

function line(pct, n, cls, who) {
  if (n < state.meta.minPolar) return `<div class="line"><span class="track"></span><span class="few">${n} reviews, too few</span></div>`;
  return `<div class="line" title="${who}: ${pct}% positive from ${n} reviews with an opinion">
    <span class="track"><span class="fill ${cls}" style="width:${pct}%"></span></span>
    <span><b style="color:var(--ink)">${pct}%</b> of ${n.toLocaleString()}</span></div>`;
}
function reviewCompare(p, d) {
  const mine = p.tea[prefs.skin];
  const theirs = d.reviews[prefs.skin];
  const rows = state.meta.aspects
    .map(([, label], i) => `<div class="row"><span class="lab">${label}</span>
      <div class="pair">${line(mine[i].pct, mine[i].n, "o", "original")}${line(theirs[i][0], theirs[i][1], "d", "dupe")}</div></div>`)
    .join("");
  return `<div class="legend"><span class="key"><span class="sw o"></span>original</span>
      <span class="key"><span class="sw d"></span>dupe</span><span>% of reviews with an opinion that are positive</span></div>
    <div class="rows">${rows}</div>
    <p class="muted small">Rough signal: our sentence reader agrees with a human about 56% of the time.</p>`;
}

// ---------- reviews (skin tea) ----------
function skinPills() {
  return `<div class="pills" role="radiogroup" aria-label="your skin">${SKINS.map(
    ([k, label]) => `<button class="pill" role="radio" data-skin="${k}" aria-checked="${prefs.skin === k}">${label}</button>`,
  ).join("")}</div>`;
}
function teaHTML(p) {
  if (!p.tea) {
    return `<div class="card empty"><div class="big">🫙</div><p><b>No reviews for this one in our data.</b><br>
      Review insights come from Sephora's reviews, and ${esc(p.brand)} ${p.src === "sephora" ? "has too few" : "isn't sold there"}.
      The ingredients tab still works!</p></div>`;
  }
  const rows = p.tea[prefs.skin];
  const body = state.meta.aspects
    .map(([, label], i) => {
      const r = rows[i];
      const bar =
        r.n >= state.meta.minPolar
          ? `<div class="line" title="${r.pct}% positive from ${r.n} reviews; similar products ${r.base ?? "n/a"}%">
            <span class="track"><span class="fill o" style="width:${r.pct}%"></span>${r.base != null ? `<span class="tick" style="left:${r.base}%"></span>` : ""}</span>
            <span><b style="color:var(--ink)">${r.pct}%</b> of ${r.n.toLocaleString()}</span></div>`
          : `<span class="few">${r.n} reviews with an opinion</span>`;
      return `<div class="tea-row"><span class="lab"><b>${label}</b></span>
        <span class="v ${r.v}">${VERDICT_TEXT[r.v]}</span>
        <span class="bar-cell">${bar}</span>
        ${r.note ? `<span class="note">💡 ${esc(r.note)}</span>` : ""}</div>`;
    })
    .join("");
  const quotes = p.quotes[prefs.skin] || {};
  const withQuotes = state.meta.aspects.filter(([k]) => quotes[k]?.length);
  if (!view.quoteAspect || !quotes[view.quoteAspect]) view.quoteAspect = withQuotes[0]?.[0] ?? null;
  const chips = withQuotes
    .map(([k, label]) => `<button class="chip-btn" data-aspect="${k}" aria-pressed="${k === view.quoteAspect}">${label}</button>`)
    .join("");
  const qs = (quotes[view.quoteAspect] || [])
    .map((q) => `<div class="quote ${q.p}"><span class="qi">${q.p === "pos" ? "💖" : "💔"}</span>“${esc(q.s)}”
        <span class="meta">${"★".repeat(q.r)}${"☆".repeat(5 - q.r)} · ${q.h} found this helpful</span></div>`)
    .join("");
  return `<div class="card tea-head">
      <h2>what ${WHO[prefs.skin]} say</h2>
      ${skinPills()}
      <p class="muted small">Compared with similar ${esc(p.kind)}s. Gifted and sponsored reviews are left out.</p>
      <div class="legend"><span class="key"><span class="sw o"></span>this product</span>
        <span class="key"><span class="sw base"></span>similar products</span><span>% positive</span></div>
      ${body}
      <p class="muted small">👍/👎 only when the gap is big and clear (at least ${state.meta.minPolar} reviews with an opinion). Treat the percentages as a rough signal.</p>
    </div>
    <div class="card receipts">
      <h2>receipts 🧾</h2>
      <p class="muted small">The most helpful clear sentences from ${WHO[prefs.skin]}.</p>
      ${withQuotes.length ? `<div class="aspect-chips">${chips}</div><div class="quotes">${qs}</div>` : `<p class="muted">No clear quotes yet for this skin type.</p>`}
    </div>`;
}

// ---------- similar ----------
function similarHTML(p, embedded = false) {
  const list = (p.similar || []).map(([id, sim]) => [state.byId.get(id), sim]).filter(([r]) => r);
  if (!list.length) return embedded ? "" : `<div class="card empty"><p>No close formulas found.</p></div>`;
  return `<div class="card">
    ${embedded ? "" : `<h2>similar formulas, any price</h2><p class="muted small">Same kind of product, most ingredients in common.</p>`}
    <div class="plist">${list
      .map(([r, sim]) => productRow(r, `<span class="simpct" title="formula similarity">${Math.round(sim * 100)}%<small>similar</small></span>`))
      .join("")}</div></div>`;
}

// ---------- events ----------
function wirePanel(p) {
  const panel = $("#panel");
  panel.querySelector(".seg")?.addEventListener("click", (e) => {
    const b = e.target.closest("button[data-mf]");
    if (!b) return;
    view.matchFilter = b.dataset.mf;
    renderPanel(p);
  });
  panel.querySelector(".aspect-chips")?.addEventListener("click", (e) => {
    const b = e.target.closest("button[data-aspect]");
    if (!b) return;
    view.quoteAspect = b.dataset.aspect;
    renderPanel(p);
  });
  panel.querySelector(".pills")?.addEventListener("click", (e) => {
    const b = e.target.closest("button[data-skin]");
    if (!b) return;
    prefs.skin = b.dataset.skin;
    savePrefs();
    renderPanel(p);
  });
}

