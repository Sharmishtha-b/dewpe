// dewpe: everything is precomputed into data/*.json, so this page just loads and renders.
// Routes: #/  #/p/<id>  #/shop?…  #/check  #/shelf  #/compare/<a>/<b>  #/about

import {
  $, esc, prefs, savePrefs, onPrefs, state, loadIndex, searchBox, thumb, toggleShelf, onShelf, addToCompare,
  toast, shorten, SKINS, NEED_EMOJI,
} from "./core.js";
import { renderProduct } from "./product.js";
import { renderShop } from "./shop.js";
import { renderChecker } from "./checker.js";
import { renderShelf } from "./shelf.js";
import { renderCompare } from "./compare.js";

const NAV = [
  ["", "🔍", "dupes"],
  ["shop", "🛍️", "shop"],
  ["check", "🧪", "checker"],
  ["shelf", "🧴", "my shelf"],
  ["compare", "⚖️", "compare"],
];

function route() {
  const h = location.hash.replace(/^#\/?/, "");
  // old links: #p=P218700&skin=oily
  if (h.startsWith("p=")) {
    const q = new URLSearchParams(h);
    return { name: "p", args: [q.get("p")] };
  }
  const [path, query] = h.split("?");
  const [name, ...args] = path.split("/").map(decodeURIComponent);
  return { name: name || "", args, query };
}

async function render() {
  const r = route();
  const view = $("#view");
  const root = document.createElement("div");
  root.className = "page";
  view.replaceChildren(root);
  document.querySelectorAll(".nav a").forEach((a) =>
    a.setAttribute("aria-current", a.dataset.route === (r.name === "p" ? "" : r.name) ? "page" : "false"),
  );
  if (r.name === "p" && r.args[0]) await renderProduct(root, r.args[0]);
  else if (r.name === "shop") renderShop(root, r.query);
  else if (r.name === "check") renderChecker(root);
  else if (r.name === "shelf") await renderShelf(root);
  else if (r.name === "compare") await renderCompare(root, r.args.filter((x) => x && x !== "_"));
  else if (r.name === "about") root.innerHTML = aboutHTML();
  else renderHome(root);
  updateBadges();
}

function updateBadges() {
  const shelf = $('.nav a[data-route="shelf"] .count');
  const cmp = $('.nav a[data-route="compare"] .count');
  if (shelf) shelf.textContent = prefs.shelf.length || "";
  if (cmp) cmp.textContent = prefs.compare.length || "";
}

// ---------- home ----------
function renderHome(root) {
  const popular = state.index.filter((p) => p.best >= 2 && p.src === 0).sort((a, b) => b.reviews - a.reviews);
  const tries = popular.slice(0, 4);
  const cards = popular.slice(4, 10);
  root.innerHTML = `
    <section class="card search-card">
      <label for="q" class="search-label">find a cheaper dupe for a product you love</label>
      <div class="search">
        <span class="search-icon" aria-hidden="true">🔍</span>
        <input id="q" type="search" autocomplete="off" spellcheck="false" placeholder="try “argan oil” or “glow recipe”…"
          role="combobox" aria-expanded="false" aria-controls="results" aria-autocomplete="list">
        <ul id="results" class="results" role="listbox" hidden></ul>
      </div>
      <div class="try"><span class="try-label">try:</span>${tries
        .map((p) => `<a class="chip-btn" href="#/p/${encodeURIComponent(p.id)}">${esc(p.brand)} ${esc(shorten(p.name, 26))}</a>`)
        .join("")}</div>
      <p class="muted small">${state.index.length.toLocaleString()} products from ${new Set(state.index.map((p) => p.brand)).size.toLocaleString()} brands</p>
    </section>
    <section class="tiles">
      <a class="tile" href="#/shop"><span class="te">🛍️</span><b>shop by need</b><span>“a moisturiser for oily skin, under $$”</span></a>
      <a class="tile" href="#/check"><span class="te">🧪</span><b>ingredient checker</b><span>paste any label, see what everything does</span></a>
      <a class="tile" href="#/shelf"><span class="te">🧴</span><b>my shelf</b><span>build your routine, catch clashes, save money</span></a>
      <a class="tile" href="#/compare"><span class="te">⚖️</span><b>compare</b><span>any two products, side by side</span></a>
    </section>
    <section class="card">
      <h2>💸 popular dupes</h2>
      <div class="dupe-grid">${cards
        .map((p) => `<a class="mini" href="#/p/${encodeURIComponent(p.id)}">${thumb(p, 60)}<span><span class="brand-sm">${esc(p.brand)}</span><span class="mini-name">${esc(shorten(p.name, 46))}</span>
          <span class="tag t-dupe">${p.dupes} cheaper option${p.dupes === 1 ? "" : "s"}</span></span></a>`)
        .join("")}</div>
    </section>
    <section class="card">
      <h2>🎯 shop by concern</h2>
      <div class="chiprow">${state.meta.needs
        .map(([k, l]) => `<a class="chip-btn" href="#/shop?kind=serum&need=${k}">${NEED_EMOJI[k] || ""} ${esc(l.toLowerCase())}</a>`)
        .join("")}</div>
    </section>`;
  searchBox($("#q"), $("#results"), (p) => (location.hash = `#/p/${encodeURIComponent(p.id)}`));
}

function aboutHTML() {
  return `<div class="how">
    <div class="card"><h2>💸 how dupes are found</h2>
      <p>A dupe has to be the same kind of product, from another brand, cheaper, and add no irritants (fragrance, essential oils, drying alcohol…).
      Candidates get a five-check report card: ingredient overlap, ingredient order, key actives, texture &amp; format, and what it's for.</p>
      <p><b>near twin</b>: passes everything. <b>close match</b>: same idea, some differences. <b>similar vibe</b>: cheaper and shares a good
      part of the formula, but misses something important (we always say what).</p></div>
    <div class="card"><h2>🏷️ where prices come from</h2>
      <p>Sephora products have exact prices (March 2023), compared per ml. Products from other stores have no prices in our data, so they get
      their brand's typical price range ($ to $$$$): from the brand's Sephora prices when Sephora sells it, otherwise a hand-written estimate.
      Use <b>🛒 check price</b> for today's price.</p></div>
    <div class="card"><h2>🎯 how good is it?</h2>
      <p>On 30 hand-checked pairs the report card agreed with a human <span class="score">90%</span> of the time, but those pairs were used to tune
      it. On 10 pairs labelled blind it was <span class="score">60%</span>, the same as always guessing “close”. Ingredient lists alone can't tell
      everything (no concentrations, no textures), so read the report card, not just the badge.</p></div>
    <div class="card"><h2>🫖 how the review insights work</h2>
      <p>Every Sephora review sentence is matched to seven topics (hydration, texture, breakouts, irritation, scent, oil control, value)
      and read as positive or negative, then compared with similar products for the same skin type. It finds the right topic
      <span class="score">93%</span> of the time; positive vs negative agrees with a human <span class="score">56%</span> of the time, so
      treat the percentages as a rough signal.</p></div>
    <div class="card"><h2>📦 data</h2>
      <p>Sephora products and reviews: public Kaggle dataset (March 2023). More products and brands: the Skinsort product database on Kaggle
      (2023), ingredient lists only. Not affiliated with Sephora, Skinsort or any brand.</p></div>
  </div>`;
}

// ---------- my skin (skin type + avoid list) ----------
function renderMySkin() {
  const box = $("#myskin");
  box.innerHTML = `<div class="card">
    <div class="myskin-head"><h2>🌸 my skin</h2><button class="x" id="myskin-close" aria-label="close">✕</button></div>
    <p class="muted small">Saved in this browser only. Used to rank products and flag things you want to avoid.</p>
    <div class="flabel">skin type</div>
    <div class="pills" role="radiogroup" aria-label="skin type">${SKINS.map(
      ([k, l]) => `<button class="pill" role="radio" data-skin="${k}" aria-checked="${prefs.skin === k}">${l}</button>`,
    ).join("")}</div>
    <div class="flabel">avoid list</div>
    <div class="chiprow">${state.meta.avoid
      .map(([k, l]) => `<button class="chip-btn" data-avoid="${k}" aria-pressed="${prefs.avoid.includes(k)}">${esc(l)}</button>`)
      .join("")}</div>
  </div>`;
}
function setupMySkin() {
  const btn = $("#myskin-btn");
  const box = $("#myskin");
  btn.addEventListener("click", () => {
    box.hidden = !box.hidden;
    btn.setAttribute("aria-expanded", String(!box.hidden));
    if (!box.hidden) renderMySkin();
  });
  box.addEventListener("click", (e) => {
    if (e.target.closest("#myskin-close")) {
      box.hidden = true;
      btn.setAttribute("aria-expanded", "false");
      return;
    }
    const s = e.target.closest("button[data-skin]");
    const a = e.target.closest("button[data-avoid]");
    if (s) prefs.skin = s.dataset.skin;
    else if (a) {
      const k = a.dataset.avoid;
      prefs.avoid = prefs.avoid.includes(k) ? prefs.avoid.filter((x) => x !== k) : [...prefs.avoid, k];
    } else return;
    savePrefs();
    renderMySkin();
  });
}
function skinBadge() {
  const label = SKINS.find(([k]) => k === prefs.skin)?.[1] ?? "";
  $("#myskin-btn").innerHTML = `🌸 my skin${prefs.skin !== "all" ? `: ${label.split(" ").slice(1).join(" ")}` : ""}${prefs.avoid.length ? ` · avoiding ${prefs.avoid.length}` : ""}`;
}

// ---------- buttons that appear everywhere ----------
function setupActions() {
  document.addEventListener("click", (e) => {
    const b = e.target.closest("button[data-act]");
    if (!b) return;
    const id = b.dataset.id;
    if (b.dataset.act === "shelf") {
      toggleShelf(id);
      const on = !!onShelf(id);
      document.querySelectorAll(`button[data-act="shelf"][data-id="${CSS.escape(id)}"]`).forEach((x) => {
        x.classList.toggle("on", on);
        x.setAttribute("aria-pressed", String(on));
        x.textContent = on ? "💖 on your shelf" : "🤍 add to shelf";
      });
      toast(on ? "added to your shelf 💖" : "removed from your shelf");
      updateBadges();
    } else if (b.dataset.act === "compare") {
      if (b.dataset.with) {
        prefs.compare = [b.dataset.with, id];
        savePrefs(false);
        location.hash = `#/compare/${encodeURIComponent(b.dataset.with)}/${encodeURIComponent(id)}`;
        return;
      }
      const list = addToCompare(id);
      updateBadges();
      if (list.length === 2) location.hash = `#/compare/${list.map(encodeURIComponent).join("/")}`;
      else toast("added to compare ⚖️ pick one more");
    }
  });
}

// ---------- boot ----------
async function boot() {
  await loadIndex();
  $(".nav").innerHTML = NAV.map(
    ([r, e, l]) => `<a href="#/${r}" data-route="${r}"><span aria-hidden="true">${e}</span> ${l}${r === "shelf" || r === "compare" ? ` <span class="count"></span>` : ""}</a>`,
  ).join("");
  setupMySkin();
  setupActions();
  skinBadge();
  onPrefs((rerender) => {
    skinBadge();
    updateBadges();
    if (rerender) render();
  });
  window.addEventListener("hashchange", () => {
    render();
    window.scrollTo({ top: 0 });
  });
  render();
}

boot().catch((err) => {
  console.error(err);
  $("#view").innerHTML = `<div class="card empty"><div class="big">🥲</div><h2>couldn't load the products</h2><p>Check your connection and refresh the page.</p></div>`;
});
