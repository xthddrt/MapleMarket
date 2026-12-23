// Excel-style column filters for the Backtest, Scalp and Fair price tables (owner, 2026-10-11: "each column lets me
// filter based off it like how a filter in excel would work"). Every header gets a ▾: sort ascending / descending, and
// a filter. A number column: at least / at most (1,000 / 1.5k / 2m accepted; the column's range is shown, since a
// percent column holds 0.25 for 25%); a time column the same with dates; a text column: a tick-list of its values (of
// the rows the other filters leave), with a search box. Filters combine (all must hold); the table's footer totals are
// over the rows shown. A page uses it as: colFilter.head(k) in each header cell, colFilter.pass(r) in its filter,
// colFilter.wire(COLS, S, drawTable) after drawing the table, and an element #cfnote for "N column filters · clear".
const colFilter = (() => {
  const MOST = 300;   // the values a text column's list draws at once: the rest by its search (the Variants tab's Stats has
  //                     ~100,000 since the never-sold ones, 2026-12-23: a tick-box each took over 1 GB); the ticks are kept for all
  const F = {};   // column key -> {min, max} (numbers / times) | {vals: Set of the values kept, as text}
  let cols = [], state = null, redraw = null, pop = null;
  const css = document.createElement("style");
  css.textContent = `
    .cf { display: inline-block; margin-left: 4px; padding: 0 3px; border-radius: 3px; color: var(--muted); cursor: pointer; }
    .cf:hover { background: var(--chip); color: var(--ink); }
    .cf.on { background: #2f6fde; color: #fff; }
    #cfpop { position: absolute; z-index: 20; background: var(--panel); border: 1px solid var(--line); border-radius: 8px;
             box-shadow: 0 4px 16px rgba(0,0,0,.18); padding: 8px; width: 250px; font-size: 13px; font-weight: 400; color: var(--ink); }
    #cfpop button { font: inherit; padding: 3px 8px; border: 1px solid var(--line); border-radius: 5px; background: var(--panel); color: var(--ink); cursor: pointer; }
    #cfpop button.pri { background: #2f6fde; border-color: #2f6fde; color: #fff; }
    #cfpop .row { display: flex; gap: 6px; align-items: center; margin: 4px 0; }
    #cfpop .row > span { width: 62px; color: var(--muted); }
    #cfpop input[type=text], #cfpop input[type=search], #cfpop input[type=datetime-local] { font: inherit; flex: 1; min-width: 0;
             padding: 3px 6px; border: 1px solid var(--line); border-radius: 5px; background: var(--panel); color: var(--ink); }
    #cfpop .list { max-height: 220px; overflow: auto; border: 1px solid var(--line); border-radius: 5px; padding: 4px; margin: 4px 0; }
    #cfpop .list label { display: flex; gap: 6px; align-items: center; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    #cfpop hr { border: 0; border-top: 1px solid var(--line); margin: 6px 0; }
    #cfpop .hint { color: var(--muted); font-size: 12px; }`;
  document.head.appendChild(css);

  const escH = v => String(v).replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
  const raw = (r, k) => { const v = r[k]; return typeof v === "boolean" ? (v ? "yes" : "no") : v; };
  const asText = v => v == null || v === "" ? "(blank)" : String(v);
  const isNumCol = k => { const c = cols.find(x => x[0] === k); return c && c[3] === "num"; };
  const isTime = vals => vals.length > 0 && vals.every(v => v > 1e12 && v < 1e13);   // unix ms
  function passOne(r, k) {
    const f = F[k], v = raw(r, k);
    if (f.vals) return f.vals.has(asText(v));
    return typeof v === "number" && (f.min == null || v >= f.min) && (f.max == null || v <= f.max);
  }
  const pass = (r, except) => Object.keys(F).every(k => k === except || passOne(r, k));
  const head = k => `<span class="cf${F[k] ? " on" : ""}" data-cf="${k}" title="Sort and filter">▾</span>`;
  function num(s) {   // "1,500" / "1.5k" / "2m" / "-3" -> number; "" -> null; junk -> NaN
    s = String(s).trim().toLowerCase().replace(/[, _]/g, "");
    if (!s) return null;
    const m = s.match(/^(-?[\d.]+)([km]?)$/);
    return m ? parseFloat(m[1]) * ({k: 1e3, m: 1e6}[m[2]] || 1) : NaN;
  }
  const local = ms => { const d = new Date(ms - new Date(ms).getTimezoneOffset() * 60000); return d.toISOString().slice(0, 16); };
  const short = v => Math.abs(v) >= 1e6 ? (v / 1e6).toLocaleString(undefined, {maximumFractionDigits: 2}) + "m"
    : Math.abs(v) >= 1e4 ? (v / 1e3).toLocaleString(undefined, {maximumFractionDigits: 1}) + "k"
    : v.toLocaleString(undefined, {maximumFractionDigits: 4});
  function close() { if (pop) { pop.remove(); pop = null; } }
  function open(k, anchor) {
    close();
    const c = cols.find(x => x[0] === k), others = (state.pool ? state.pool() : state.items).filter(r => pass(r, k));   // (pool: the rows a page's tick box leaves)
    pop = document.createElement("div");
    pop.id = "cfpop";
    const sortBtns = `<div class="row"><button data-s="1">Sort ${isNumCol(k) ? "smallest first" : "A → Z"}</button>
      <button data-s="-1">${isNumCol(k) ? "Largest first" : "Z → A"}</button></div><hr>`;
    let body, ticks = null, vals = [], counts = null;   // (ticks: a text column's values ticked, drawn or not)
    if (isNumCol(k)) {
      const vals = others.map(r => raw(r, k)).filter(v => typeof v === "number" && isFinite(v));
      const time = isTime(vals), f = F[k] || {};
      let lo = null, hi = null;   // (one by one: Safari takes no more than 65,536 values in one Math.min(...))
      for (const v of vals) { if (lo == null || v < lo) lo = v; if (hi == null || v > hi) hi = v; }
      const inp = (id, v) => time ? `<input type="datetime-local" id="${id}" value="${v == null ? "" : local(v)}">`
        : `<input type="text" id="${id}" value="${v == null ? "" : v}" placeholder="any">`;
      body = `<div class="row"><span>At least</span>${inp("cfmin", f.min)}</div>
        <div class="row"><span>At most</span>${inp("cfmax", f.max)}</div>
        <div class="hint">${vals.length ? `In this column: ${time ? `${new Date(lo).toLocaleString()} – ${new Date(hi).toLocaleString()}`
          : `${short(lo)} to ${short(hi)}`}` : "No numbers in this column"}${time ? "" : " · 1.5k, 2m work"}. Blanks are hidden while a number filter is on.</div>`;
      pop.dataset.time = time ? "1" : "";
    } else {
      counts = new Map();
      others.forEach(r => { const t = asText(raw(r, k)); counts.set(t, (counts.get(t) || 0) + 1); });
      vals = [...counts.keys()].sort(new Intl.Collator(undefined, {numeric: true}).compare);
      ticks = new Set(F[k] ? vals.filter(v => F[k].vals.has(v)) : vals);
      body = `<input type="search" id="cfq" placeholder="Search values" style="width:100%">
        <div class="list"><label><input type="checkbox" id="cfall"> <b>(Select all <span id="cffound"></span>)</b></label><div id="cflist"></div></div>`;
    }
    pop.innerHTML = `${sortBtns}${body}<div class="row" style="justify-content:flex-end;margin-top:6px">
      <button id="cfclear">Clear filter</button><button class="pri" id="cfok">OK</button></div>`;
    document.body.appendChild(pop);
    const b = anchor.getBoundingClientRect();
    pop.style.top = `${window.scrollY + b.bottom + 4}px`;
    pop.style.left = `${Math.max(8, Math.min(window.scrollX + b.left - 120, window.scrollX + document.documentElement.clientWidth - 266))}px`;
    pop.querySelectorAll("[data-s]").forEach(x => x.onclick = () => { state.sort = {k, dir: +x.dataset.s}; close(); redraw(); });
    if (!isNumCol(k)) {
      let found = vals;   // (the values the search leaves: "Select all" is all of them, drawn or not)
      const syncAll = () => { pop.querySelector("#cfall").checked = found.length > 0 && found.every(v => ticks.has(v)); };
      const list = () => {
        const q = pop.querySelector("#cfq").value.trim().toLowerCase(), el = pop.querySelector("#cflist");
        found = q ? vals.filter(v => v.toLowerCase().includes(q)) : vals;
        pop.querySelector("#cffound").textContent = found.length > MOST ? `${found.length.toLocaleString()} found` : "shown";
        el.innerHTML = found.slice(0, MOST).map((v, i) => `<label><input type="checkbox" data-i="${i}" ${ticks.has(v) ? "checked" : ""}>
          <span>${escH(v)}</span> <span class="hint">${counts.get(v)}</span></label>`).join("")
          + (found.length > MOST ? `<div class="hint">${(found.length - MOST).toLocaleString()} more: search to see them</div>` : "");
        el.querySelectorAll("input").forEach(x => x.onchange = () => { const v = found[+x.dataset.i]; if (x.checked) ticks.add(v); else ticks.delete(v); syncAll(); });
        syncAll();
      };
      pop.querySelector("#cfq").oninput = list;
      pop.querySelector("#cfall").onchange = e => { for (const v of found) if (e.target.checked) ticks.add(v); else ticks.delete(v); list(); };
      list();
      pop.querySelector("#cfq").focus();
    }
    pop.querySelector("#cfclear").onclick = () => { delete F[k]; close(); redraw(); };
    pop.querySelector("#cfok").onclick = () => {
      if (isNumCol(k)) {
        const time = pop.dataset.time === "1";
        const get = id => { const v = pop.querySelector(id).value; return time ? (v ? new Date(v).getTime() : null) : num(v); };
        const mn = get("#cfmin"), mx = get("#cfmax");
        if (Number.isNaN(mn) || Number.isNaN(mx)) { pop.querySelector(".hint").textContent = "Type a number, e.g. 1500, 1.5k or 2m."; return; }
        if (mn == null && mx == null) delete F[k]; else F[k] = {min: mn, max: mx};
      } else {
        // every value ticked: no filter (values that later appear stay in, as in Excel's "select all")
        if (ticks.size === vals.length) delete F[k]; else F[k] = {vals: ticks};
      }
      close();
      redraw();
    };
    pop.addEventListener("keydown", e => { if (e.key === "Enter") pop.querySelector("#cfok").click(); if (e.key === "Escape") close(); });
  }
  document.addEventListener("mousedown", e => { if (pop && !pop.contains(e.target) && !e.target.closest(".cf")) close(); });
  document.addEventListener("keydown", e => { if (e.key === "Escape") close(); });
  function wire(c, s, draw) {
    cols = c; state = s; redraw = draw;
    document.querySelectorAll("#tbl .cf").forEach(x => x.onclick = e => { e.stopPropagation(); open(x.dataset.cf, x); });
    const note = document.getElementById("cfnote"), n = Object.keys(F).length;
    if (note) {
      note.innerHTML = n ? `${n} column filter${n > 1 ? "s" : ""} on · <a href="#" id="cfclearall">clear all</a>` : "";
      const a = document.getElementById("cfclearall");
      if (a) a.onclick = e => { e.preventDefault(); Object.keys(F).forEach(k => delete F[k]); redraw(); };
    }
  }
  return {head, pass: r => pass(r), wire};
})();
