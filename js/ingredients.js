// Ingredient lists: parsing pasted text, labelling each ingredient, and formula similarity.
// The rules come from data/rules.json, exported from the same YAML files the Python side uses.

import { esc, loadRules, loadVectors, prefs, state, titleCase, avoidLabel } from "./core.js";

const HERO_WINDOW = 15;

let compiled = null;
function compile(rules) {
  const one = (r) => ({ ...r, set: new Set(r.exact), res: r.re.map((p) => new RegExp(p)) });
  return {
    roles: rules.roles.map(one),
    actives: rules.actives.map(one),
    flags: rules.flags.map(one),
    synonyms: rules.synonyms,
  };
}
export async function ready() {
  if (!compiled) compiled = compile(await loadRules());
  return compiled;
}
const hit = (r, t) => r.set.has(t) || r.res.some((re) => re.test(t));

// ---------- parsing (a port of clean/ingredients.py) ----------
const JUNK = ["please be aware", "ingredient list", "subject to change", "may contain", "formulated without",
  "free of", "natural origin", "naturally derived", "refer to the", "packaging"];
const QUALIFIERS = /\b(?:certified organic|organic|wildcrafted|unrefined|virgin|cold pressed|coldpressed)\b/g;
const MARKETING = /\b(?:ingredients?|helps?|provides?|supports?|improves?|boosting|properties|skin[’']s|appearance|blend|complex of)\b/;
const WATER = /^(?:purified |deionized |distilled )?(?:water|aqua|eau)(?:\/(?:water|aqua|eau))*$/;
const FRAG = /^(?:fragrance|parfum|perfume)(?:\/(?:fragrance|parfum|perfume))*$/;
const SLASH_CHEM = /polymer|triglyceride|caprate|caprylate|acrylate|taurate|esters?\b|glucoside|glycerides/;

function splitTop(text) {
  const out = [];
  let buf = "";
  let depth = 0;
  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    if ("([".includes(ch)) depth++;
    else if (")]".includes(ch)) depth = Math.max(0, depth - 1);
    if (ch === "," && depth === 0 && !(/\d/.test(text[i - 1] || "") && /\d/.test(text[i + 1] || ""))) {
      out.push(buf);
      buf = "";
      continue;
    }
    buf += ch;
  }
  out.push(buf);
  return out;
}
function stripBrackets(t) {
  let out = "";
  let depth = 0;
  for (const ch of t) {
    if ("([".includes(ch)) { depth++; out += " "; }
    else if (")]".includes(ch)) { if (depth) depth--; out += " "; }
    else if (!depth) out += ch;
  }
  return out;
}
function stripAlias(t) {
  const parts = t.split("/");
  if (parts.length > 1 && !SLASH_CHEM.test(t) && parts.every((p) => p.split(" ").length >= 2)) return parts[0];
  return t;
}
export function normToken(raw, syn) {
  let t = raw.trim();
  if (!t || /^[*†‡^]/.test(t)) return null;
  t = t.split(/\.\s/)[0].toLowerCase().replace(/\\/g, "/");
  if (JUNK.some((p) => t.includes(p))) return null;
  t = t.replace(/^[^:,()]{0,40}:\s*(?=\S)/, "");
  t = t.replace(/[*†‡^®™•]/g, "").replace(/\d+(?:\.\d+)?\s*%/g, " ");
  t = stripBrackets(t).replace(QUALIFIERS, " ").replace(/\bsunscreen\b/g, " ");
  if (MARKETING.test(t)) return null;
  t = t.replace(/(?<=[a-z])-(?=[a-z])/g, "").replace(/\s*\/\s*/g, "/");
  t = t.replace(/\/(?:extrait|cire|huile|beurre|parfum de)\b.*$/, "");
  t = t.replace(/\s+/g, " ").replace(/^[ .,;:\-/]+|[ .,;:\-/]+$/g, "").replace(/^and /, "");
  if (!t || t.length > 80 || t.split(" ").length > 10 || !/[a-z]/.test(t)) return null;
  if (WATER.test(t)) return "water";
  if (FRAG.test(t)) return "fragrance";
  if (syn[t]) return syn[t];
  const s = stripAlias(t);
  return syn[s] ?? s;
}
export function parseList(text, syn) {
  let s = text.replace(/\r/g, "");
  // one ingredient per line (common when copying from a site) -> commas
  if ((s.match(/\n/g) || []).length > (s.match(/,/g) || []).length) s = s.replace(/\n+/g, ", ");
  s = s.replace(/^\s*(ingredients|inci)\s*:/i, "").replace(/\s+/g, " ");
  const seen = new Set();
  for (const part of splitTop(s)) {
    const t = normToken(part, syn);
    if (t) seen.add(t);
  }
  return [...seen];
}

// ---------- labelling ----------
export function annotate(tokens, R) {
  return tokens.map((t, i) => {
    const actives = R.actives.filter((r) => hit(r, t));
    const flags = R.flags.filter((r) => hit(r, t) && (r.max == null || i < r.max));
    const role = R.roles.find((r) => hit(r, t));
    return { t, i, actives, flags, role };
  });
}
export function summary(tokens, R) {
  const heroes = R.actives.filter((r) => tokens.slice(0, HERO_WINDOW).some((t) => hit(r, t)));
  const flags = R.flags.filter((r) => tokens.some((t, i) => hit(r, t) && (r.max == null || i < r.max)));
  const avoidRoles = R.roles.filter((r) => r.avoid && tokens.some((t) => hit(r, t)));
  const avoid = [...flags.filter((f) => f.id !== "sunscreen").map((f) => f.id), ...avoidRoles.map((r) => r.id)];
  return { heroes, flags, avoid };
}

export function ingredientListHTML(tokens, R, { compact = false } = {}) {
  const rows = annotate(tokens, R);
  const mine = new Set(prefs.avoid);
  return `<ol class="ings ${compact ? "compact" : ""}">${rows
    .map((r) => {
      const avoided = r.flags.some((f) => mine.has(f.id)) || (r.role?.avoid && mine.has(r.role.id));
      const chips = [
        ...r.actives.map((a) => `<span class="ichip active">⭐ ${esc(a.label)}</span>`),
        ...r.flags.map((f) => `<span class="ichip ${f.level === "caution" ? "caution" : "info"}" title="${esc(f.why || "")}">${f.level === "caution" ? "⚠️" : "ℹ️"} ${esc(f.label)}</span>`),
        r.role ? `<span class="ichip role">${esc(r.role.label)}</span>` : "",
      ].join("");
      const what = r.flags.find((f) => f.level === "caution")?.why || r.actives[0]?.what || r.role?.what || "No description yet.";
      return `<li class="${avoided ? "avoided" : ""}">
        <span class="ipos">${r.i + 1}</span>
        <span class="ibody"><span class="iname">${esc(titleCase(r.t))}</span>${chips}
        ${what && !compact ? `<span class="iwhat">${esc(what)}</span>` : ""}
        ${avoided ? `<span class="avoid-hit">🚫 on your avoid list</span>` : ""}</span>
      </li>`;
    })
    .join("")}</ol>`;
}

export function summaryHTML(tokens, R) {
  const s = summary(tokens, R);
  const mine = s.avoid.filter((a) => prefs.avoid.includes(a));
  const cautions = s.flags.filter((f) => f.level === "caution");
  const info = s.flags.filter((f) => f.level !== "caution");
  return `<div class="sum-grid">
    <div class="sum"><small>key actives</small><b>${s.heroes.length ? s.heroes.map((h) => esc(h.label)).join(", ") : "none: it's a base formula"}</b></div>
    <div class="sum ${cautions.length ? "warnish" : "okish"}"><small>heads-ups</small><b>${cautions.length ? cautions.map((f) => esc(f.label)).join(", ") : "nothing flagged ✨"}</b></div>
    <div class="sum ${mine.length ? "bad" : "okish"}"><small>your avoid list</small><b>${prefs.avoid.length ? (mine.length ? "🚫 " + mine.map((a) => esc(avoidLabel(a))).join(", ") : "all clear 💖") : "not set yet"}</b></div>
  </div>
  ${info.length ? `<div class="info-row">${info.map((f) => `<span class="tag">ℹ️ ${esc(f.label)}</span>`).join("")}</div>` : ""}`;
}

// ---------- formula similarity (position-weighted TF-IDF, like dupes/vectorize.py) ----------
const posW = (k) => 1 / Math.log2(k + 2);
function weights(tokens, V) {
  const w = new Map();
  let norm = 0;
  tokens.slice(0, 30).forEach((t, k) => {
    const id = V.ids.get(t);
    const v = (id == null ? V.maxIdf : V.idf[id]) * posW(k);
    norm += v * v;
    if (id != null) w.set(id, v);
  });
  norm = Math.sqrt(norm) || 1;
  for (const [k, v] of w) w.set(k, v / norm);
  return w;
}
export async function vectorsReady() {
  const V = await loadVectors();
  if (!V.ids) {
    V.ids = new Map(V.vocab.map((t, i) => [t, i]));
    V.maxIdf = Math.max(...V.idf);
    V.norms = V.p.map((ids) => Math.sqrt(ids.reduce((s, id, k) => s + (V.idf[id] * posW(k)) ** 2, 0)) || 1);
  }
  return V;
}
// Products whose formula is most like this token list: [[similarity, indexRow], ...]
export function mostSimilar(tokens, V, k = 12, filter = () => true) {
  const w = weights(tokens, V);
  const out = [];
  V.p.forEach((ids, row) => {
    if (!ids.length || !filter(state.index[row])) return;
    let dot = 0;
    for (let j = 0; j < ids.length; j++) {
      const v = w.get(ids[j]);
      if (v) dot += (v * V.idf[ids[j]] * posW(j)) / V.norms[row];
    }
    if (dot > 0.05) out.push([dot, state.index[row]]);
  });
  return out.sort((a, b) => b[0] - a[0]).slice(0, k);
}
export function similarity(tokensA, tokensB, V) {
  const a = weights(tokensA, V);
  const b = weights(tokensB, V);
  let dot = 0;
  for (const [k, v] of a) if (b.has(k)) dot += v * b.get(k);
  return dot;
}
