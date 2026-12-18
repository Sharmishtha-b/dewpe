// My shelf: saved products as a morning and night routine, in the right order, with
// warnings about combinations that tend to irritate and how much dupe swaps could save.

import { esc, prefs, savePrefs, state, loadProduct, thumb, money, tierText, priceLine, KIND_EMOJI } from "./core.js";

// Usual layering order, thinnest to thickest; sunscreen last in the morning.
const ORDER = ["makeup remover", "cleanser", "toner", "exfoliator", "essence", "serum", "treatment",
  "eye cream", "moisturiser", "face oil", "sunscreen"];
const EXTRAS = new Set(["mask", "sheet mask", "eye mask", "lip care", "self tanner"]);
const ACIDS = ["aha", "bha", "pha"];
// Rinse-off products are on the skin for a minute, so they don't count towards clashes, and
// two cleansers is just double cleansing.
const RINSE_OFF = new Set(["cleanser", "makeup remover"]);

const has = (p, ...acts) => acts.some((a) => p.heroes.includes(a));
const exfoliating = (p) => has(p, ...ACIDS) || p.kind === "exfoliator";
const names = (ps) => ps.map((p) => `<b>${esc(p.brand)} ${esc(p.name)}</b>`).join(" + ");

// Each rule: (products in one slot, slot) -> [message, products involved] or null
function slotWarnings(all, slot) {
  const out = [];
  const list = all.filter((p) => !RINSE_OFF.has(p.kind));
  const retinoid = list.filter((p) => has(p, "retinoids"));
  const acids = list.filter((p) => has(p, ...ACIDS));
  const bpo = list.filter((p) => has(p, "benzoyl_peroxide"));
  const vitc = list.filter((p) => has(p, "vitamin_c"));
  const exf = list.filter(exfoliating);
  if (retinoid.length && acids.length)
    out.push(["caution", `Retinoids and exfoliating acids in the same ${slot} routine can irritate. Many people use them on alternate nights.`, [...retinoid, ...acids]]);
  if (retinoid.length && bpo.length)
    out.push(["caution", `Benzoyl peroxide with a retinoid at the same time is drying, and can make some retinoids less effective. Use them at different times.`, [...retinoid, ...bpo]]);
  if (bpo.length && vitc.length)
    out.push(["info", `Benzoyl peroxide can make vitamin C less effective. Try vitamin C in the morning and benzoyl peroxide at night.`, [...bpo, ...vitc]]);
  if (exf.length >= 2 && !(retinoid.length && acids.length))
    out.push(["caution", `${exf.length} exfoliating products in one routine is a lot. Over-exfoliating shows up as stinging, redness and flaking.`, exf]);
  if (slot === "morning" && retinoid.length)
    out.push(["info", `Retinoids are usually used at night: sunlight breaks many of them down.`, retinoid]);
  const byKind = {};
  list.filter((p) => !EXTRAS.has(p.kind)).forEach((p) => (byKind[p.kind] ||= []).push(p));
  for (const [kind, ps] of Object.entries(byKind))
    if (ps.length > 1 && !["serum", "treatment"].includes(kind))
      out.push(["info", `Two ${kind}s in your ${slot} routine. Usually one is enough.`, ps]);
  return out;
}

function stepNo(list) {
  return [...list].sort((a, b) => ORDER.indexOf(a.kind) - ORDER.indexOf(b.kind));
}

export async function renderShelf(root) {
  const items = prefs.shelf.map((s) => ({ ...s, p: state.byId.get(s.id) })).filter((s) => s.p);
  if (!items.length) {
    root.innerHTML = `<div class="card empty"><div class="big">🧴</div>
      <h2>your shelf is empty</h2>
      <p>Tap <b>🤍 add to shelf</b> on any product to build your routine. We'll put it in the right order,
      flag combinations that can irritate, and show what you'd save with dupes.</p>
      <div class="btnrow center"><a class="btn primary" href="#/">find a product</a><a class="btn" href="#/shop">shop by need</a></div></div>`;
    return;
  }
  const am = stepNo(items.filter((s) => s.slot !== "pm" && !EXTRAS.has(s.p.kind)).map((s) => s.p));
  const pm = stepNo(items.filter((s) => s.slot !== "am" && !EXTRAS.has(s.p.kind)).map((s) => s.p));
  const extras = items.filter((s) => EXTRAS.has(s.p.kind)).map((s) => s.p);

  const warnings = [...slotWarnings(am, "morning"), ...slotWarnings(pm, "night")];
  const usesActives = items.some((s) => has(s.p, "retinoids", ...ACIDS) || s.p.kind === "exfoliator");
  if (am.length && !am.some((p) => p.kind === "sunscreen" || p.needs.includes("sun")))
    warnings.push([usesActives ? "caution" : "info",
      usesActives ? "You're using retinoids or acids but have no sunscreen in your morning routine. They make skin more sensitive to the sun."
        : "No sunscreen in your morning routine yet. It's the step dermatologists agree on most.", []]);

  const slotBtns = (s) =>
    `<span class="seg mini" role="radiogroup" aria-label="when">${[["am", "☀️"], ["pm", "🌙"], ["both", "☀️🌙"]]
      .map(([k, l]) => `<button role="radio" data-slot="${k}" data-id="${esc(s.id)}" aria-checked="${s.slot === k}" title="${k === "both" ? "morning and night" : k === "am" ? "morning only" : "night only"}">${l}</button>`)
      .join("")}</span>`;
  const routine = (title, list) =>
    `<div class="card routine"><h2>${title}</h2>${
      list.length
        ? `<ol class="steps">${list
            .map((p) => `<li><span class="stepn"></span>${thumb(p, 56)}
              <a href="#/p/${encodeURIComponent(p.id)}" class="step-text"><span class="brand-sm">${KIND_EMOJI[p.kind] || ""} ${esc(p.kind)}</span><span class="step-name">${esc(p.name)}</span></a></li>`)
            .join("")}</ol>`
        : `<p class="muted small">Nothing here yet.</p>`
    }</div>`;

  root.innerHTML = `
    <div class="card">
      <h2>🧴 my shelf <span class="muted small">(${items.length} product${items.length === 1 ? "" : "s"}, saved in this browser)</span></h2>
      <div class="plist">${items
        .map((s) => `<div class="prow static">${thumb(s.p, 60)}
          <a class="prow-text" href="#/p/${encodeURIComponent(s.id)}"><span class="brand-sm">${esc(s.p.brand)}</span><span class="prow-name">${esc(s.p.name)}</span><span class="prow-meta">${priceLine(s.p)}</span></a>
          ${EXTRAS.has(s.p.kind) ? `<span class="muted small">extra</span>` : slotBtns(s)}
          <button class="x" data-remove="${esc(s.id)}" aria-label="remove ${esc(s.p.name)}">✕</button></div>`)
        .join("")}</div>
    </div>
    ${warnings.length ? `<div class="card"><h2>⚠️ worth knowing</h2>${warnings
      .map(([lvl, msg, ps]) => `<div class="warn ${lvl === "info" ? "soft" : ""}"><span class="ico">${lvl === "info" ? "💡" : "⚠️"}</span><span>${msg}${ps.length ? `<br><small>${names([...new Set(ps)])}</small>` : ""}</span></div>`)
      .join("")}<p class="muted small">General guidance from ingredient lists, not medical advice. Your dermatologist's plan wins.</p></div>`
      : `<div class="card okcard">💖 No clashes spotted in your routine.</div>`}
    <div class="routine-grid">${routine("☀️ morning", am)}${routine("🌙 night", pm)}</div>
    ${extras.length ? `<div class="card"><h2>🧖 extras</h2><p class="muted small">Masks, lip care and tanners: whenever you like.</p><div class="plist">${extras
      .map((p) => `<a class="prow" href="#/p/${encodeURIComponent(p.id)}">${thumb(p, 60)}<span class="prow-text"><span class="brand-sm">${esc(p.brand)}</span><span class="prow-name">${esc(p.name)}</span></span></a>`)
      .join("")}</div></div>` : ""}
    <div class="card" id="swaps"><h2>💸 dupe swaps</h2><p class="muted small loading">looking for cheaper swaps…</p></div>`;

  root.addEventListener("click", onClick);
  swaps(items.map((s) => s.p));
}

function onClick(e) {
  const rm = e.target.closest("[data-remove]");
  const slot = e.target.closest("button[data-slot]");
  if (rm) {
    prefs.shelf = prefs.shelf.filter((s) => s.id !== rm.dataset.remove);
    savePrefs();
  } else if (slot) {
    const s = prefs.shelf.find((x) => x.id === slot.dataset.id);
    if (s) s.slot = slot.dataset.slot;
    savePrefs();
  }
}

async function swaps(products) {
  const docs = await Promise.all(products.map((p) => loadProduct(p.id).catch(() => null)));
  const rows = [];
  let total = 0;
  docs.forEach((d) => {
    if (!d) return;
    const best = d.dupes.find((x) => x.match !== "similar");
    if (!best) return;
    let save = "";
    if (best.basis === "exact" && best.savings != null && d.price != null) {
      const perBottle = d.price - best.price;
      if (perBottle > 0) total += perBottle;
      save = `${Math.round(best.savings)}% cheaper per ${d.unit === "ml" ? "ml" : "item"}${perBottle > 0 ? ` · ${money(perBottle)} less per bottle` : ""}`;
    } else save = `${tierText(best.tier)} instead of ${tierText(d.tier)} (estimate)`;
    rows.push(`<div class="swap"><span>${esc(d.name)}</span><span class="arrow">→</span>
      <a href="#/p/${encodeURIComponent(best.id)}"><b>${esc(best.brand)}</b> ${esc(best.name)}</a>
      <span class="badge ${best.match}">${best.match === "dupe" ? "✅ near twin" : "🫧 close"}</span><span class="muted small">${save}</span></div>`);
  });
  const box = document.querySelector("#swaps");
  if (!box) return;
  box.innerHTML = `<h2>💸 dupe swaps</h2>${
    rows.length
      ? `${total > 0 ? `<p class="bigsave">Swapping could save about <b>${money(Math.round(total))}</b> per round of refills (exact prices only).</p>` : ""}${rows.join("")}`
      : `<p class="muted">No near-twin or close dupes for your shelf. You're already shopping smart ✨</p>`
  }`;
}
