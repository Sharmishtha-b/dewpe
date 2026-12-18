// Shop by need: pick a product type, what it's for and a budget; get a ranked list.

import { esc, prefs, state, productRow, avoidHits, tierText, thumb, productActions, priceLine, KIND_EMOJI, NEED_EMOJI, WHO } from "./core.js";

const SHOW = 40;
const PRIOR = [4.1, 40]; // ratings are pulled toward 4.1 as if from 40 extra reviews

export function parseShopQuery(q) {
  const h = new URLSearchParams(q || "");
  return {
    kind: h.get("kind") || "moisturiser",
    need: h.get("need") || "",
    max: Number(h.get("max") || 0),
    sort: h.get("sort") || "best",
  };
}
const toQuery = (f) => {
  const h = new URLSearchParams();
  for (const [k, v] of Object.entries(f)) if (v) h.set(k, v);
  return h.toString();
};

// How good a pick a product is: review score (when there are enough reviews), skin fit and
// how many key actives it has. Products without Sephora reviews get a neutral score.
export function pickScore(p) {
  let s = p.reviews >= 10 && p.rating != null ? (p.rating * p.reviews + PRIOR[0] * PRIOR[1]) / (p.reviews + PRIOR[1]) : 3.95;
  if (prefs.skin !== "all") {
    if (p.skins.includes(prefs.skin)) s += 0.15;
    else if (p.skins.length) s -= 0.25;
  }
  return s + Math.min(p.heroes.length, 3) * 0.03;
}

function results(f) {
  return state.index.filter(
    (p) =>
      p.kind === f.kind &&
      (!f.need || p.needs.includes(f.need)) &&
      (!f.max || (p.tier != null && p.tier <= f.max)) &&
      !avoidHits(p).length,
  );
}

export function renderShop(root, query) {
  const f = parseShopQuery(query);
  const all = results(f).map((p) => [pickScore(p), p]);
  all.sort((a, b) => b[0] - a[0]);
  const top = all[0];
  // best value: the cheapest of the strong picks
  const strong = all.filter(([s]) => top && s >= top[0] - 0.25 && s >= 3.9);
  const value = [...strong].sort((a, b) => (a[1].tier ?? 9) - (b[1].tier ?? 9) || (a[1].price ?? 1e9) - (b[1].price ?? 1e9) || b[0] - a[0])[0];
  const sorted =
    f.sort === "cheap"
      ? [...all].sort((a, b) => (a[1].tier ?? 9) - (b[1].tier ?? 9) || (a[1].price ?? 1e9) - (b[1].price ?? 1e9))
      : f.sort === "reviews"
        ? [...all].sort((a, b) => b[1].reviews - a[1].reviews)
        : all;

  const chip = (key, val, label, on) =>
    `<button class="chip-btn" data-k="${key}" data-v="${esc(val)}" aria-pressed="${on}">${label}</button>`;
  const kinds = state.meta.kinds.map((k) => chip("kind", k, `${KIND_EMOJI[k] || ""} ${k}`, f.kind === k)).join("");
  const needs = [["", "anything"], ...state.meta.needs].map(([k, l]) => chip("need", k, `${NEED_EMOJI[k] || "💫"} ${l.toLowerCase()}`, f.need === k)).join("");
  const budgets = [[0, "any price"], [1, "$ budget"], [2, "$$ or less"], [3, "$$$ or less"]].map(([k, l]) => chip("max", k, l, f.max === k)).join("");
  const pick = (title, emoji, why, item) =>
    item
      ? `<div class="card pick"><div class="pick-h">${emoji} ${title}</div>
        <a class="pick-body" href="#/p/${encodeURIComponent(item[1].id)}">${thumb(item[1], 88)}
          <span><span class="brand-sm">${esc(item[1].brand)}</span><span class="dupe-name">${esc(item[1].name)}</span>
          <span class="dupe-sub">${priceLine(item[1])}${item[1].rating != null ? ` · ${item[1].rating.toFixed(1)}★ (${item[1].reviews.toLocaleString()})` : ""}</span></span></a>
        <p class="muted small">${why}</p>${productActions(item[1])}</div>`
      : "";

  root.innerHTML = `
    <div class="card">
      <h2>🛍️ shop by need</h2>
      <p class="muted small">Pick what you're after. Your skin type and avoid list (top right, 🌸 my skin) are used too.</p>
      <div class="flabel">I need a</div><div class="chiprow">${kinds}</div>
      <div class="flabel">for</div><div class="chiprow">${needs}</div>
      <div class="flabel">budget</div><div class="chiprow">${budgets}</div>
    </div>
    ${
      all.length
        ? `<div class="pick-grid">
            ${pick("top pick", "🏆", top[1].reviews >= 10 ? `Best reviewed${prefs.skin !== "all" ? ` and suited to ${WHO[prefs.skin].replace(" reviewers", "")} skin` : ""}.` : "Best match on ingredients (no reviews in our data).", top)}
            ${value && value[1].id !== top[1].id ? pick("best value", "💸", `The cheapest of the strong picks: ${tierText(value[1].tier)} vs ${tierText(top[1].tier)}.`, value) : ""}
          </div>
          <div class="card">
            <div class="list-head"><b>${all.length.toLocaleString()} ${esc(f.kind)}${all.length === 1 ? "" : "s"}</b>
              <label class="sort">sort <select id="sort">
                <option value="best" ${f.sort === "best" ? "selected" : ""}>best match</option>
                <option value="cheap" ${f.sort === "cheap" ? "selected" : ""}>cheapest first</option>
                <option value="reviews" ${f.sort === "reviews" ? "selected" : ""}>most reviewed</option>
              </select></label></div>
            <div class="plist">${sorted.slice(0, SHOW).map(([, p]) => productRow(p)).join("")}</div>
            ${all.length > SHOW ? `<p class="muted small center">Showing ${SHOW} of ${all.length.toLocaleString()}. Narrow it down with a need or budget.</p>` : ""}
          </div>`
        : `<div class="card empty"><div class="big">🫥</div><p><b>Nothing matches all of that.</b><br>Try a bigger budget, a different need, or fewer things on your avoid list.</p></div>`
    }
    <p class="muted small center">Ratings are from Sephora reviews (March 2023). Products from other stores have no reviews in our data, so they're ranked on ingredients only.</p>`;

  root.querySelectorAll(".chiprow").forEach((row) =>
    row.addEventListener("click", (e) => {
      const b = e.target.closest("button[data-k]");
      if (!b) return;
      const next = { ...f, [b.dataset.k]: b.dataset.k === "max" ? Number(b.dataset.v) : b.dataset.v };
      location.hash = `#/shop?${toQuery(next)}`;
    }),
  );
  root.querySelector("#sort")?.addEventListener("change", (e) => {
    location.hash = `#/shop?${toQuery({ ...f, sort: e.target.value })}`;
  });
}
