// Shared state, data loading, saved preferences and small helpers.

export const SKINS = [
  ["all", "✨ any skin"],
  ["dry", "🏜️ dry"],
  ["oily", "💦 oily"],
  ["combination", "🌗 combo"],
  ["normal", "🌸 normal"],
];
export const WHO = {
  all: "reviewers",
  dry: "dry-skin reviewers",
  oily: "oily-skin reviewers",
  combination: "combo-skin reviewers",
  normal: "normal-skin reviewers",
};
export const KIND_EMOJI = {
  cleanser: "🫧", "makeup remover": "🧽", toner: "💧", essence: "💧", serum: "🧪", treatment: "🎯",
  exfoliator: "✨", moisturiser: "🧴", "face oil": "🌻", sunscreen: "☀️", "eye cream": "👁️",
  "eye mask": "😴", mask: "🧖", "sheet mask": "🧖", "lip care": "💋", "self tanner": "🌞",
};
export const NEED_EMOJI = { acne: "🎯", hydration: "💧", aging: "⏳", spots: "🌗", glow: "✨", redness: "🌹", pores: "🫧", sun: "☀️" };

export const state = {
  meta: null, // index.json minus products
  index: [], // decoded product rows
  byId: new Map(),
  cache: new Map(),
  rules: null,
  vectors: null,
};

// ---------- helpers ----------
export const $ = (sel, root = document) => root.querySelector(sel);
export const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
export const esc = (s) =>
  String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
export const money = (x) => (x == null ? "n/a" : Number.isInteger(x) ? `$${x}` : `$${x.toFixed(2)}`);
export const fold = (s) => s.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
export const shorten = (s, n) => (s.length > n ? s.slice(0, n - 1).trimEnd() + "…" : s);
export const tierText = (t) => (t ? "$".repeat(t) : "?");
export const titleCase = (s) => s.replace(/\b([a-z])/g, (m) => m.toUpperCase());
export const priceUrl = (p) => `https://www.google.com/search?tbm=shop&q=${encodeURIComponent(`${p.brand} ${p.name}`)}`;

export function priceLine(p) {
  if (p.price != null) return `${money(p.price)}${p.size ? ` · ${esc(shorten(p.size, 24))}` : ""}`;
  if (p.tier) return `<span title="typical price for this brand (estimate)">${tierText(p.tier)} · price estimate</span>`;
  return `<span class="muted">price unknown</span>`;
}

// ---------- saved preferences (this browser only) ----------
const KEY = "dewpe:v2";
const defaults = { skin: "all", avoid: [], shelf: [], compare: [] };
export const prefs = { ...defaults, ...safeParse(localStorage.getItem(KEY)) };
function safeParse(s) {
  try {
    return JSON.parse(s) || {};
  } catch {
    return {};
  }
}
const listeners = new Set();
// rerender=false: the caller updates the page itself (e.g. a shelf button)
export function savePrefs(rerender = true) {
  localStorage.setItem(KEY, JSON.stringify(prefs));
  listeners.forEach((fn) => fn(rerender));
}
export const onPrefs = (fn) => listeners.add(fn);

export const onShelf = (id) => prefs.shelf.find((s) => s.id === id);
export function toggleShelf(id, slot = "both") {
  if (onShelf(id)) prefs.shelf = prefs.shelf.filter((s) => s.id !== id);
  else prefs.shelf.push({ id, slot });
  savePrefs(false);
}
export function addToCompare(id) {
  prefs.compare = [...prefs.compare.filter((x) => x !== id), id].slice(-2);
  savePrefs(false);
  return prefs.compare;
}

// ---------- data ----------
export async function loadIndex() {
  const idx = await (await fetch("data/index.json")).json();
  const { products, ...meta } = idx;
  state.meta = meta;
  state.index = products.map((r) => {
    const [id, brand, name, kind, price, tier, rating, reviews, best, dupes, avoid, heroes, needs, skins, src] = r;
    const p = {
      id, brand, name, price, tier, rating, reviews, best, dupes, src,
      kind: meta.kinds[kind],
      avoid: avoid.map((i) => meta.avoid[i][0]),
      heroes: heroes.map((i) => meta.actives[i][0]),
      needs: needs.map((i) => meta.needs[i][0]),
      skins: skins.map((i) => meta.skins[i]),
      hay: fold(`${brand} ${name}`),
      row: state.index.length,
    };
    return p;
  });
  state.index.forEach((p, i) => {
    p.row = i;
    state.byId.set(p.id, p);
  });
}

export async function loadProduct(id) {
  if (!state.cache.has(id)) {
    const res = await fetch(`data/p/${encodeURIComponent(id)}.json`);
    if (!res.ok) throw new Error(`no product ${id}`);
    state.cache.set(id, await res.json());
  }
  return state.cache.get(id);
}

export async function loadRules() {
  if (!state.rules) state.rules = await (await fetch("data/rules.json")).json();
  return state.rules;
}
export async function loadVectors() {
  if (!state.vectors) state.vectors = await (await fetch("data/vectors.json")).json();
  return state.vectors;
}

export const avoidLabel = (id) => state.meta.avoid.find((a) => a[0] === id)?.[1] ?? id;
export const activeLabel = (id) => state.meta.actives.find((a) => a[0] === id)?.[1] ?? id;
export const needLabel = (id) => state.meta.needs.find((a) => a[0] === id)?.[1] ?? id;
export const avoidHits = (p) => p.avoid.filter((a) => prefs.avoid.includes(a));

// ---------- search ----------
export function search(q, limit = 8) {
  const terms = fold(q).split(/\s+/).filter(Boolean);
  if (!terms.length) return [];
  const scored = [];
  for (const p of state.index) {
    if (!terms.every((t) => p.hay.includes(t))) continue;
    const starts = p.hay.startsWith(terms[0]) || fold(p.name).startsWith(terms[0]) ? 1 : 0;
    scored.push([p.reviews, starts, p.best > 0 ? 1 : 0, -p.name.length, p]);
  }
  scored.sort((a, b) => b[0] - a[0] || b[1] - a[1] || b[2] - a[2] || b[3] - a[3]);
  return scored.slice(0, limit).map((s) => s[4]);
}

// A search box with a dropdown. onPick(product) is called with the chosen index row.
export function searchBox(input, list, onPick, limit = 8) {
  let hits = [];
  let active = -1;
  const show = () => {
    if (!input.value.trim()) {
      list.hidden = true;
      input.setAttribute("aria-expanded", "false");
      return;
    }
    list.innerHTML = hits.length
      ? hits
          .map(
            (p, i) => `<li role="option" id="${list.id}-${i}" data-id="${esc(p.id)}" aria-selected="${i === active}">
              ${thumb(p, 34)}
              <span class="r-text"><span class="r-brand">${esc(p.brand)}</span><span class="r-name">${esc(p.name)}</span></span>
              ${p.best >= 2 ? `<span class="tag t-dupe">💸 dupe</span>` : p.best === 1 ? `<span class="tag">cheaper lookalikes</span>` : ""}
            </li>`,
          )
          .join("")
      : `<li class="r-empty">no matches, try a brand or a simpler word 🫧</li>`;
    list.hidden = false;
    input.setAttribute("aria-expanded", "true");
    input.setAttribute("aria-activedescendant", active >= 0 ? `${list.id}-${active}` : "");
  };
  const pick = (id) => {
    input.value = "";
    hits = [];
    show();
    onPick(state.byId.get(id));
  };
  input.addEventListener("input", () => {
    hits = search(input.value, limit);
    active = hits.length ? 0 : -1;
    show();
  });
  input.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      if (!hits.length) return;
      active = (active + (e.key === "ArrowDown" ? 1 : -1) + hits.length) % hits.length;
      show();
    } else if (e.key === "Enter" && active >= 0) {
      e.preventDefault();
      pick(hits[active].id);
    } else if (e.key === "Escape") {
      input.value = "";
      hits = [];
      show();
    }
  });
  list.addEventListener("mousedown", (e) => {
    const li = e.target.closest("li[data-id]");
    if (li) {
      e.preventDefault();
      pick(li.dataset.id);
    }
  });
  input.addEventListener("blur", () => setTimeout(() => (list.hidden = true), 120));
}

// ---------- product illustrations ----------
// No product photos are available for most products, so each gets a little illustrated
// container: shape by kind, pastel colour by brand.
const PASTELS = [
  ["#ffd1e6", "#d94a8c"], ["#e4dbff", "#8565d8"], ["#ffe6d4", "#c76a2b"], ["#d6f3e6", "#2f8a5f"],
  ["#d9ecff", "#3a78c2"], ["#fff1c2", "#a77d00"], ["#f9d7f2", "#a8459a"], ["#e0f4f7", "#2b8796"],
];
function hash(s) {
  let h = 2166136261;
  for (const c of s) h = Math.imul(h ^ c.charCodeAt(0), 16777619);
  return h >>> 0;
}
const SHAPE = {
  serum: "dropper", "face oil": "dropper", essence: "dropper", treatment: "dropper",
  moisturiser: "jar", mask: "jar", "eye cream": "jar",
  cleanser: "tube", sunscreen: "tube", exfoliator: "tube", "lip care": "tube", "self tanner": "tube",
  toner: "pump", "makeup remover": "pump",
  "sheet mask": "sheet", "eye mask": "sheet",
};
// Each pack: its outline, and the label box the brand name is printed in (x, y, width, height).
function packs(ink) {
  const body = `fill="#fff" stroke="${ink}" stroke-width="2"`;
  return {
    dropper: [`<rect x="25" y="3" width="14" height="9" rx="4" fill="${ink}"/><rect x="28" y="11" width="8" height="7" fill="${ink}" opacity=".75"/>
      <rect x="13" y="17" width="38" height="44" rx="11" ${body}/>`, [16, 29, 32, 20]],
    jar: [`<rect x="9" y="12" width="46" height="13" rx="5" fill="${ink}"/>
      <rect x="6" y="24" width="52" height="34" rx="12" ${body}/>`, [10, 31, 44, 20]],
    tube: [`<path d="M14 4h36l-5 42H19z" ${body} stroke-linejoin="round"/>
      <rect x="21" y="46" width="22" height="14" rx="4" fill="${ink}"/>`, [18, 12, 28, 24]],
    pump: [`<path d="M27 3h16v5h-9v6h-7z" fill="${ink}"/><rect x="24" y="13" width="14" height="7" rx="2" fill="${ink}" opacity=".75"/>
      <rect x="13" y="19" width="38" height="42" rx="10" ${body}/>`, [16, 29, 32, 20]],
    sheet: [`<path d="M8 6h48v52H8z" ${body} stroke-linejoin="round"/>
      <path d="M8 14h48" stroke="${ink}" stroke-width="2" stroke-dasharray="3 3"/>`, [11, 22, 42, 26]],
  };
}
// Split a brand name into at most two balanced lines.
function brandLines(brand) {
  const words = brand.replace(/\s+/g, " ").trim().toUpperCase().split(" ");
  if (words.length === 1 || brand.length <= 9) return [words.join(" ")];
  let best = [words.join(" ")], gap = Infinity;
  for (let i = 1; i < words.length; i++) {
    const a = words.slice(0, i).join(" "), b = words.slice(i).join(" ");
    const g = Math.max(a.length, b.length);
    if (g < gap) { gap = g; best = [a, b]; }
  }
  return best;
}
const initials = (brand) =>
  (brand.match(/[A-Za-z0-9]+/g) || ["?"]).filter((w) => !/^(the|and|of|by)$/i.test(w))
    .slice(0, 2).map((w) => w[0]).join("").toUpperCase() || "?";

// A little illustrated pack: shape by product type, colour by brand, brand name on the label.
// Small sizes show the brand's initials, because a full name would be unreadable.
export function thumb(p, size = 56) {
  const [bg, ink] = PASTELS[hash(p.brand) % PASTELS.length];
  const shape = SHAPE[p.kind] || "jar";
  const [outline, [lx, ly, lw, lh]] = packs(ink)[shape];
  const cx = lx + lw / 2;
  let label;
  if (size < 56) {
    const t = initials(p.brand);
    const fs = Math.min(13, lw / (t.length * 0.72));
    label = `<text x="${cx}" y="${ly + lh / 2 + fs * 0.36}" text-anchor="middle" font-size="${fs.toFixed(1)}" font-weight="700" fill="${ink}">${esc(t)}</text>`;
  } else {
    const lines = brandLines(p.brand);
    const showKind = size >= 80 && p.kind;
    const fs = Math.min(lines.length === 1 ? 8.5 : 7, (lh - (showKind ? 5 : 0)) / (lines.length * 1.15));
    const top = ly + (lh - lines.length * fs * 1.15 - (showKind ? 5 : 0)) / 2 + fs * 0.9;
    label = lines.map((line, i) => {
      const natural = line.length * fs * 0.66;
      const fit = natural > lw ? ` textLength="${lw}" lengthAdjust="spacingAndGlyphs"` : "";
      return `<text x="${cx}" y="${(top + i * fs * 1.15).toFixed(1)}" text-anchor="middle" font-size="${fs.toFixed(1)}" font-weight="800" letter-spacing=".2" fill="${ink}"${fit}>${esc(line)}</text>`;
    }).join("");
    if (showKind) {
      const y = top + (lines.length - 1) * fs * 1.15 + 6;
      label += `<text x="${cx}" y="${y.toFixed(1)}" text-anchor="middle" font-size="4.2" font-weight="700" fill="${ink}" opacity=".7" letter-spacing=".4">${esc(p.kind.toUpperCase())}</text>`;
    }
  }
  return `<svg class="thumb" width="${size}" height="${size}" viewBox="0 0 64 64" aria-hidden="true" font-family="Nunito, sans-serif">
    <rect width="64" height="64" rx="16" fill="${bg}"/>${outline}${label}</svg>`;
}

// ---------- shared bits of UI ----------
export function productActions(p, { compareWith } = {}) {
  const on = onShelf(p.id);
  return `<div class="actions">
    <button class="act ${on ? "on" : ""}" data-act="shelf" data-id="${esc(p.id)}" aria-pressed="${!!on}">${on ? "💖 on your shelf" : "🤍 add to shelf"}</button>
    <button class="act" data-act="compare" data-id="${esc(p.id)}" ${compareWith ? `data-with="${esc(compareWith)}"` : ""}>⚖️ compare${compareWith ? " with original" : ""}</button>
    <a class="act" href="${priceUrl(p)}" target="_blank" rel="noopener">🛒 check price</a>
  </div>`;
}

export function productRow(p, extra = "") {
  const hits = avoidHits(p);
  return `<a class="prow" href="#/p/${encodeURIComponent(p.id)}">
    ${thumb(p, 60)}
    <span class="prow-text">
      <span class="brand-sm">${esc(p.brand)}</span>
      <span class="prow-name">${esc(p.name)}</span>
      <span class="prow-meta">${priceLine(p)}${p.rating != null ? ` · ${p.rating.toFixed(1)}★ (${p.reviews.toLocaleString()})` : ""}</span>
      ${hits.length ? `<span class="avoid-hit">🚫 ${esc(hits.map(avoidLabel).join(", "))}</span>` : ""}
    </span>
    ${extra}
  </a>`;
}

export function toast(msg) {
  let t = $("#toast");
  if (!t) {
    t = document.createElement("div");
    t.id = "toast";
    t.setAttribute("role", "status");
    document.body.append(t);
  }
  t.textContent = msg;
  t.classList.add("show");
  clearTimeout(toast._t);
  toast._t = setTimeout(() => t.classList.remove("show"), 2200);
}
