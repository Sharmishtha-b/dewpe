// Compare two products side by side: price, actives, flags, shared ingredients, reviews.

import {
  $, esc, prefs, savePrefs, state, loadProduct, searchBox, thumb, money, tierText, priceUrl,
  avoidHits, avoidLabel, activeLabel, needLabel, WHO, SKINS,
} from "./core.js";
import { vectorsReady, similarity } from "./ingredients.js";

export async function renderCompare(root, ids) {
  const [a, b] = (ids.length ? ids : prefs.compare).map((id) => state.byId.get(id)).concat([null, null]);
  const slot = (p, n) =>
    p
      ? `<div class="cslot filled">${thumb(p, 104)}<a href="#/p/${encodeURIComponent(p.id)}"><span class="brand-sm">${esc(p.brand)}</span><span class="dupe-name">${esc(p.name)}</span></a>
          <button class="btn tiny" data-swap="${n}">change</button></div>`
      : `<div class="cslot"><div class="search small-search"><span class="search-icon" aria-hidden="true">🔍</span>
          <input id="cs${n}" type="search" autocomplete="off" placeholder="pick product ${n + 1}…" role="combobox" aria-expanded="false"
            aria-controls="cr${n}" aria-autocomplete="list" aria-label="pick product ${n + 1}"><ul id="cr${n}" class="results" role="listbox" hidden></ul></div></div>`;
  root.innerHTML = `<div class="card"><h2>⚖️ compare</h2><p class="muted small">Two products side by side: price, what's in them and what reviewers say.</p>
      <div class="cslots">${slot(a, 0)}<span class="vs">vs</span>${slot(b, 1)}</div></div>
    <div id="cmp-out"></div>`;
  const pick = (n) => (p) => {
    const next = [a?.id, b?.id];
    next[n] = p.id;
    go(next);
  };
  [0, 1].forEach((n) => {
    const input = $(`#cs${n}`);
    if (input) searchBox(input, $(`#cr${n}`), pick(n));
  });
  root.querySelectorAll("[data-swap]").forEach((btn) =>
    btn.addEventListener("click", () => {
      const next = [a?.id, b?.id];
      next[Number(btn.dataset.swap)] = null;
      go(next);
    }),
  );
  if (a && b) table(a, b);
}

function go(ids) {
  prefs.compare = ids.filter(Boolean);
  savePrefs();
  location.hash = `#/compare/${ids.map((x) => (x ? encodeURIComponent(x) : "_")).join("/")}`;
}

async function table(a, b) {
  const out = $("#cmp-out");
  out.innerHTML = `<div class="card loading">lining them up… ⚖️</div>`;
  const [A, B, V] = await Promise.all([loadProduct(a.id), loadProduct(b.id), vectorsReady()]);
  const sim = similarity(A.ingredients, B.ingredients, V);
  const setB = new Set(B.ingredients);
  const setA = new Set(A.ingredients);
  const shared = A.ingredients.filter((t) => setB.has(t));
  const onlyA = A.ingredients.filter((t) => !setB.has(t));
  const onlyB = B.ingredients.filter((t) => !setA.has(t));
  const per = (p) => (p.perUnit != null ? `$${p.perUnit.toFixed(2)} / ${p.unit === "ml" ? "ml" : "item"}` : "n/a");
  const price = (p) => (p.price != null ? money(p.price) : p.tier ? `${tierText(p.tier)} (typical)` : "unknown");
  const list = (xs) => (xs.length ? xs.map(esc).join(", ") : "none");
  const rows = [
    ["type", esc(A.kind), esc(B.kind)],
    ["price", price(A), price(B)],
    ["size", esc(A.size || "n/a"), esc(B.size || "n/a")],
    ["price per ml", per(A), per(B)],
    ["rating", A.rating != null ? `${A.rating.toFixed(1)}★ · ${A.reviews.toLocaleString()} reviews` : "no reviews in our data", B.rating != null ? `${B.rating.toFixed(1)}★ · ${B.reviews.toLocaleString()} reviews` : "no reviews in our data"],
    ["key actives", list(A.heroes.map(activeLabel)), list(B.heroes.map(activeLabel))],
    ["good for", list(A.needs.map((n) => needLabel(n).toLowerCase())), list(B.needs.map((n) => needLabel(n).toLowerCase()))],
    ["heads-ups", A.cautions.length ? "⚠️ " + list(A.cautions) : "nothing flagged ✨", B.cautions.length ? "⚠️ " + list(B.cautions) : "nothing flagged ✨"],
    ["your avoid list", avoidCell(a), avoidCell(b)],
  ];
  const cheaper = cheaperText(A, B);
  out.innerHTML = `
    <div class="card">
      <div class="simbig"><b>${Math.round(sim * 100)}%</b><span>formula similarity<br><small>${shared.length} shared ingredients · ${cheaper}</small></span></div>
      <table class="ctable"><thead><tr><th></th><th>${esc(A.brand)}</th><th>${esc(B.brand)}</th></tr></thead>
      <tbody>${rows.map(([k, x, y]) => `<tr><th scope="row">${k}</th><td>${x}</td><td>${y}</td></tr>`).join("")}</tbody></table>
      <div class="btnrow"><a class="btn" href="${priceUrl(A)}" target="_blank" rel="noopener">🛒 ${esc(A.brand)} price</a><a class="btn" href="${priceUrl(B)}" target="_blank" rel="noopener">🛒 ${esc(B.brand)} price</a></div>
    </div>
    <div class="card">
      <h2>🧪 ingredients</h2>
      <details class="more" open><summary>in both (${shared.length})</summary><p class="inglist">${shared.map(esc).join(", ") || "none"}</p></details>
      <details class="more"><summary>only in ${esc(A.brand)} (${onlyA.length})</summary><p class="inglist">${onlyA.map(esc).join(", ") || "none"}</p></details>
      <details class="more"><summary>only in ${esc(B.brand)} (${onlyB.length})</summary><p class="inglist">${onlyB.map(esc).join(", ") || "none"}</p></details>
    </div>
    ${A.tea && B.tea ? reviewsCard(A, B) : `<p class="muted small center">Review comparison needs both products to have Sephora reviews.</p>`}`;
  out.querySelector(".pills")?.addEventListener("click", (e) => {
    const btn = e.target.closest("button[data-skin]");
    if (!btn) return;
    prefs.skin = btn.dataset.skin;
    savePrefs();
  });
}

function avoidCell(p) {
  if (!prefs.avoid.length) return `<span class="muted">not set</span>`;
  const hits = avoidHits(p);
  return hits.length ? `🚫 ${esc(hits.map(avoidLabel).join(", "))}` : "all clear 💖";
}

function cheaperText(A, B) {
  if (A.perUnit != null && B.perUnit != null && A.unit === B.unit) {
    const [lo, hi] = A.perUnit <= B.perUnit ? [A, B] : [B, A];
    const pct = Math.round(100 * (1 - lo.perUnit / hi.perUnit));
    return pct > 0 ? `${esc(lo.brand)} is ${pct}% cheaper per ${lo.unit === "ml" ? "ml" : "item"}` : "same price per ml";
  }
  if (A.tier && B.tier && A.tier !== B.tier) return `${esc((A.tier < B.tier ? A : B).brand)} is usually cheaper`;
  return "prices not comparable";
}

function reviewsCard(A, B) {
  const ta = A.tea[prefs.skin];
  const tb = B.tea[prefs.skin];
  const line = (pct, n, cls) =>
    n < state.meta.minPolar
      ? `<div class="line"><span class="track"></span><span class="few">${n} reviews, too few</span></div>`
      : `<div class="line"><span class="track"><span class="fill ${cls}" style="width:${pct}%"></span></span><span><b style="color:var(--ink)">${pct}%</b> of ${n.toLocaleString()}</span></div>`;
  return `<div class="card"><h2>🫖 what ${WHO[prefs.skin]} say</h2>
    <div class="pills" role="radiogroup" aria-label="your skin">${SKINS.map(([k, l]) => `<button class="pill" role="radio" data-skin="${k}" aria-checked="${prefs.skin === k}">${l}</button>`).join("")}</div>
    <div class="legend"><span class="key"><span class="sw o"></span>${esc(A.brand)}</span><span class="key"><span class="sw d"></span>${esc(B.brand)}</span><span>% positive</span></div>
    <div class="rows">${state.meta.aspects
      .map(([, label], i) => `<div class="row"><span class="lab">${label}</span><div class="pair">${line(ta[i].pct, ta[i].n, "o")}${line(tb[i].pct, tb[i].n, "d")}</div></div>`)
      .join("")}</div></div>`;
}
