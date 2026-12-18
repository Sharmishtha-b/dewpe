// Ingredient checker: paste any ingredient list (or pick a product) and get every ingredient
// explained, flags, your avoid list, and the products with the most similar formula.

import { $, esc, loadProduct, searchBox, productRow } from "./core.js";
import { ready, parseList, ingredientListHTML, summaryHTML, vectorsReady, mostSimilar } from "./ingredients.js";

const EXAMPLE =
  "Water, Glycerin, Niacinamide, Butylene Glycol, Cetearyl Alcohol, Dimethicone, Zinc PCA, Sodium Hyaluronate, Panthenol, Fragrance, Phenoxyethanol, Ethylhexylglycerin";

let lastText = "";

export function renderChecker(root) {
  root.innerHTML = `
    <div class="card">
      <h2>🧪 ingredient checker</h2>
      <p class="muted small">Paste the ingredient list from any product (the back of the box, a shop's website…). Each ingredient gets explained, and we find products with the most similar formula.</p>
      <label class="flabel" for="inci">ingredient list</label>
      <textarea id="inci" rows="5" placeholder="Water, Glycerin, Niacinamide, …">${esc(lastText)}</textarea>
      <p id="inci-err" class="err" hidden>Paste an ingredient list first (at least two ingredients, separated by commas).</p>
      <div class="btnrow">
        <button class="btn primary" id="check">check it ✨</button>
        <button class="btn" id="example">use an example</button>
      </div>
      <div class="or">or look up a product</div>
      <div class="search small-search">
        <span class="search-icon" aria-hidden="true">🔍</span>
        <input id="cq" type="search" autocomplete="off" spellcheck="false" placeholder="search a product to check…"
          role="combobox" aria-expanded="false" aria-controls="cresults" aria-autocomplete="list" aria-label="search a product to check">
        <ul id="cresults" class="results" role="listbox" hidden></ul>
      </div>
    </div>
    <div id="check-out"></div>`;
  const ta = $("#inci");
  ta.addEventListener("input", () => ($("#inci-err").hidden = true));
  $("#example").addEventListener("click", () => {
    ta.value = EXAMPLE;
    run(ta.value);
  });
  $("#check").addEventListener("click", () => run(ta.value));
  searchBox($("#cq"), $("#cresults"), async (p) => {
    const doc = await loadProduct(p.id);
    ta.value = doc.ingredients.join(", ");
    run(ta.value, p);
  });
  if (lastText) run(lastText);
}

async function run(text, from = null) {
  const R = await ready();
  const tokens = parseList(text, R.synonyms);
  if (tokens.length < 2) {
    $("#inci-err").hidden = false;
    $("#inci").focus();
    return;
  }
  lastText = text;
  const out = $("#check-out");
  out.innerHTML = `<div class="card loading">reading the label… 🔎</div>`;
  const V = await vectorsReady();
  const similar = mostSimilar(tokens, V, 10, (p) => !from || p.id !== from.id);
  out.innerHTML = `
    <div class="card">
      <h2>${from ? esc(`${from.brand} ${from.name}`) : "your list"}: ${tokens.length} ingredients</h2>
      ${summaryHTML(tokens, R)}
      ${ingredientListHTML(tokens, R)}
    </div>
    <div class="card">
      <h2>🔁 products with the most similar formula</h2>
      <p class="muted small">Ranked by shared ingredients, weighted so the first ingredients and rare ones count most.</p>
      <div class="plist">${similar
        .map(([sim, p]) => productRow(p, `<span class="simpct">${Math.round(sim * 100)}%<small>similar</small></span>`))
        .join("")}</div>
    </div>`;
  out.scrollIntoView({ behavior: "smooth", block: "start" });
}

