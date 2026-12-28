// Shared by review/backtest.html, scalp.html, fair.html and variants.html (gear.html takes the helpers alone): formatting,
// JSON fetches with visible errors and an export-version check, the trade list, our buy level and the price chart.
// Each page with a chart defines S (items, meta, the chart toggles ctx / log / robust / rings, item, cache), step(d) and, if
// it calls fetchItem, reloadItems() (fetch items.json again into S and redraw the page). Served by review_server.py at /chart.js.
const $ = s => document.querySelector(s);
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
const fmt = (n, d = 0) => n == null ? "–" : Number(n).toLocaleString(undefined, {maximumFractionDigits: d});
const each = n => n == null ? "–" : Number(n).toLocaleString(undefined, {maximumFractionDigits: Math.abs(n) < 100 ? 2 : 0});
const signed = n => n == null ? "–" : `<span class="${n > 0 ? "pos" : n < 0 ? "neg" : ""}">${n > 0 ? "+" : ""}${fmt(n)}</span>`;
const short = v => { const a = Math.abs(v);
  return a >= 1e9 ? +(v / 1e9).toPrecision(3) + "B" : a >= 1e6 ? +(v / 1e6).toPrecision(3) + "M" : a >= 1e4 ? +(v / 1e3).toPrecision(3) + "k" : +v.toPrecision(3) + ""; };
const pad2 = n => String(n).padStart(2, "0");
const hm = t => { const d = new Date(t); return `${pad2(d.getHours())}:${pad2(d.getMinutes())}`; };
const when = t => t == null ? "–" : new Date(t).toLocaleString(undefined, {month: "short", day: "numeric", hour: "2-digit", minute: "2-digit"});
const KIND = {s: "sold", p: "partial", f: "sold on first sight", pf: "partly sold on first sight"};
// The equipment slot an item is worn in, NX included (owner, 2026-12-22), from its id, in the game's own words
// (build_game_items.EQUIP_TYPES; every weapon type, the NX ones (170) too: "Weapon"). null: not worn
const EQUIP_SLOTS = {100: "Hat", 101: "Face Accessory", 102: "Eye Accessory", 103: "Earrings", 104: "Top", 105: "Outfit",
  106: "Bottom", 107: "Shoes", 108: "Gloves", 109: "Shield", 110: "Cape", 111: "Ring", 112: "Pendant", 113: "Belt",
  114: "Medal", 180: "Pet Equipment"};
const slotOf = id => { const k = Math.floor(Number(id) / 1e4); return (k >= 130 && k < 150) || k === 170 ? "Weapon" : EQUIP_SLOTS[k] || null; };
const pct = v => v == null ? "–" : `${(100 * v).toLocaleString(undefined, {maximumFractionDigits: Math.abs(v) < 0.1 ? 1 : 0})}%`;
const ago = t => { const m = Math.round((Date.now() - t) / 6e4); return m < 60 ? `${m} min ago` : m < 2880 ? `${(m / 60).toFixed(1)} h ago` : `${Math.round(m / 1440)} days ago`; };

// ---------- fetches: an error is shown, never a stale chart or an endless "Loading" ----------
async function getJSON(url) {
  let r;
  try { r = await fetch(url, {cache: "no-store"}); } catch (e) { throw new Error(`network error (${e.message})`); }
  if (!r.ok) {
    const why = r.status === 404 ? null : await r.json().then(j => j.error, () => null);   // (the server's own words, when it gives any)
    const err = new Error(r.status === 404 ? "not found (404)" : why || `HTTP ${r.status}`); err.status = r.status; throw err;
  }
  try { return await r.json(); } catch (e) { throw new Error("the answer was not JSON"); }
}
// An item's series no newer than the items.json shown: every file carries its run's generated_ms; an item file newer
// than the list (a refresh since the page loaded) loads items.json again first. An older one is fine: the lean refresh
// rewrites an item's file only in a run with its new sales, or when its fair moved 1% (sales_fair.run), so most items carry
// an earlier run's stamp.
// days: only the last days, the server's ?days= (the Fair tab).
async function fetchItem(api, key, days) {
  const url = `${api}/item?key=${encodeURIComponent(key)}` + (days ? `&days=${days}` : "");
  let d = await getJSON(url);
  if (d.generated_ms > S.meta.generated_ms) {
    await reloadItems();
    d = await getJSON(url);
    if (d.generated_ms > S.meta.generated_ms) throw new Error("the data is being updated right now; click the item again in a moment");
  }
  return d;
}
function fairDriftNote(m) {
  const fc = m.fair_check || {};
  return fc.drift ? `<p class="flag" style="margin:6px 0 0">The chart's fair line differs from the fair the run decided with by up to ${(100 * fc.max_rel_diff).toPrecision(2)}% (published with --allow-fair-drift).</p>` : "";
}

function tradesTable(d, fairName, runFair) {
  if (!d.buys.length && !d.fills.length) return `<p class="muted" style="margin:8px 0 0">The backtest didn't buy this item.</p>`;
  const sameFair = fairName === runFair;
  const cp = (cf, st) => d.eq ? `<td>${esc(st || "")}${cf ? ` <span class="muted">×${cf.toFixed(2)}</span>` : ""}</td>` : "";
  const buys = d.buys.map(b => [b.t, `<tr><td>${when(b.t)}</td><td>buy ${esc(b.lot.split("#")[1] ?? "")}</td>${cp(b.cf, b.stats)}<td class="num">${fmt(b.units, 1)}</td>
    <td class="num">${each(b.price)}</td><td class="num">${each(b.fair_chart)}${sameFair ? "" : ` <span class="muted">(${runFair} ${each(b.fair)})</span>`}</td>
    <td class="num">${each(b.threshold)}</td><td class="num">${each(b.next_best)}</td><td class="num">${each(b.planned_ask)}</td>
    <td class="num">${signed(b.edge)}</td><td class="num">${signed(b.lot_pnl)}</td></tr>`]);
  const fills = d.fills.map(f => [f.t, `<tr><td>${when(f.t)}</td><td>fill ${esc(f.lot.split("#")[1] ?? "")} <span class="muted">${esc(KIND[f.kind] || f.kind || "")}</span></td>${cp(f.cf, "")}
    <td class="num">${fmt(f.units, 2)}</td><td class="num">${each(f.ask)}</td><td class="num">${each(f.fair_chart)}</td>
    <td></td><td></td><td></td><td class="num">${signed(f.edge)}</td><td class="num">${signed(f.pnl)}</td></tr>`]);
  const lots = new Set(d.buys.map(b => b.lot));
  return `<details style="margin-top:10px"><summary class="muted">Our trades (${d.buys.length} buys in ${lots.size} lots, ${d.fills.length} fills)</summary>
    <div style="overflow-x:auto"><table style="margin-top:6px;white-space:nowrap"><thead><tr><th>Time</th><th>Lot</th>${d.eq ? "<th>Copy (stats, × typical)</th>" : ""}<th class="num">Units</th><th class="num">Price / ask</th>
    <th class="num">Fair (${fairName})${d.eq ? " of the item's typical copy" : ""}</th><th class="num">Threshold</th><th class="num">Next best</th><th class="num">Planned ask</th>
    <th class="num">Our edge</th><th class="num">P&amp;L (lot / fill)</th></tr></thead>
    <tbody>${[...buys, ...fills].sort((a, b) => a[0] - b[0]).map(x => x[1]).join("")}</tbody></table></div>
    <p class="muted" style="margin:4px 0 0;font-size:12px">Threshold: the buy limit fair×10^(−aσ) as the run computed it. Next best: the cheapest other offer after the buy.
      A fill is credited when the sale was seen (its time here); P&amp;L is after the ${esc(S.meta.params.fee ? 100 * S.meta.params.fee + "%" : "")} fee.</p></details>`;
}

// ---------- our buy level: the most we'd pay, now and back in time (owner, 2026-12-15) ----------
// /api/buy-level: points [t, pay, why, on, chance, fair], each holding until the next; pay 0: we wouldn't buy. The whole
// line as the 15-minute refresh left it (level_store.py) and this moment's level, asked for beside the item's own data
// (askPay) and drawn with it; this moment's again every 5 minutes while the page is open (owner, 2026-12-17: not oftener).
const PAY_EVERY = 5 * 60e3, PAYS = {};   // PAYS: key -> its answer, "asked" when
let payTimer = null;
// An equipment copy of 1 or 2 identical sales by other sellers is bought at a share of the bid from rule.least_from on, its
// why "cap 1/2", "profit 3/4" and so on; before it 3 were needed ("sales"). SHARE_N: the identical sales each share was paid
// at (1/2, 3/4: OWNER_DECISIONS 308; 1/3, 2/3: 302's, in no line since all were drawn again on 2026-12-25).
const SHARE_N = {"1/2": 1, "3/4": 2, "1/3": 1, "2/3": 2};
function payWhy(p, rule) {   // what sets the level, in words
  const [t, pay, why, on, chance] = p, r = rule || {};
  const [w, share] = String(why).split(" "), n = share ? SHARE_N[share] || +share.split("/")[0] : 0;
  const few = r.least_from != null && !(t < r.least_from) ? "no identical sale by another seller yet" : `fewer than ${r.sales ?? "enough"} sales known`;
  const base = w === "never" ? "not something we buy" : w === "sales" ? few
    : w === "held" ? (pay > 0 ? `held item: ${fmt(100 * pay / on)}% of the fair ${each(on)} (no cap or buy line)` : "held item: no fair yet")
    : w === "line" ? `${fmt(100 * (1 - r.line), 1)}% under the cheapest other offer of the hour, ${each(Math.round(pay / r.line))}`
    : w === "cap" ? `${fmt(100 * r.cap)}% of ${each(on)} × ${fmt(100 * chance, 1)}% chance it sells`
    : pay > 0 ? `${share ? "what " : ""}leaves ${fmt(r.min_profit)} profit, selling at ${each(on)}` : `can't bring ${r.min_profit ? fmt(r.min_profit) : "the minimum"} profit`;
  return share && pay > 0 ? `${share} of ${base} (${n} identical sale${n > 1 ? "s" : ""}; the whole bid from ${r.sales ?? 3})` : base;
}
const payCell = (pay, why) => {
  if (pay == null) return "–";
  if (!(pay > 0)) return `<span class="muted" title="${esc({never: "not something we buy", sales: "too few sales known", profit: "can't bring the minimum profit"}[String(why).split(" ")[0]] || "")}">no buy</span>`;
  if (!/ \d\/\d$/.test(why || "")) return each(pay);
  const share = why.split(" ")[1], n = SHARE_N[share] || share[0];
  return `${each(pay)} <span class="muted" title="${esc(share)} of the bid: ${n} identical sale${n > 1 ? "s" : ""} so far, the whole bid from 3">${esc(share)}</span>`;
};
// The point of a line ([[t, ...], ...] by time, each holding until the next) standing at t; null: none yet
const pointAt = (a, t) => { if (!a || !a.length || t < a[0][0]) return null;
  let lo = 0, hi = a.length - 1; while (lo < hi) { const m = (lo + hi + 1) >> 1; if (a[m][0] <= t) lo = m; else hi = m - 1; } return a[lo]; };
const PAY_TILE = `<div id="paytile"><b>We'd pay now</b><span class="muted">loading…</span></div>`;
const PAY_LINE = ` <span id="paytile" data-line="1" class="muted">· we'd pay now: loading…</span>`;   // (an embed's one line)
// A sale of our own stores (its flag "o", or the Variants tab's kind), and what the legends call ours
const oursSold = p => (p[6] || "").includes("o") || p[4] === "ours";
const OURS_FILL = "var(--fill, #9085e9)";
const OURS_LEGEND = `<span><svg viewBox="0 0 22 12"><path d="M11 0.5 L16.5 6 L11 11.5 L5.5 6 Z" fill="${OURS_FILL}"/></svg>our sale</span>`;
const PAY_LEGEND = `<span><svg viewBox="0 0 22 12"><line x1="1" y1="6" x2="21" y2="6" stroke="var(--buy)" stroke-width="2"/></svg>the most we'd pay (no line: no buy)</span>`;
const askPay = key => {
  const had = PAYS[key];
  if (had && Date.now() - had.asked < PAY_EVERY) return Promise.resolve(had);
  return getJSON(`/api/buy-level?key=${encodeURIComponent(key)}`).then(got => (PAYS[key] = Object.assign(got, {asked: Date.now(), live: [got.now]})),
                                                                       e => ({error: e.message}));
};
const payFirst = pay => Promise.race([pay, new Promise(f => setTimeout(f, 250))]);   // (both are in by then: one drawing, not two)
function takePay(d, got) {   // the answer into the chart's data; false: none
  if (!got || got.error) return false;
  d.pay = got.pts.filter(p => p[0] < got.live[0][0]).concat(got.live);   // (since it was asked: each live level)
  d.payNow = got.live[got.live.length - 1]; d.payRule = got.rule; d.payLabel = got.label; d.payNote = got.note;
  d.ours = got.ours || [];   // (our own buys: drawChart's red dots, "Our buy")
  d.payHeld = got.held || null;   // (a held item's real bid [pay, blend]: the line is the formula's, this a note beside it)
  return true;
}
// The level of the item shown (d: S.item) once its chart is drawn, and kept up; redraw: () => the chart drawn again
async function loadPay(d, key, pay, redraw) {
  clearTimeout(payTimer);
  if (d.payNow) payTile(d);
  const got = await pay;
  if (S.item !== d) return;
  const el = $("#paytile");
  if (got.error) { if (el && !d.payNow) el.innerHTML = `<b>We'd pay now</b><span class="flag" style="font-size:12px">not loaded: ${esc(got.error)}</span>`; }
  else if (!d.payNow) { takePay(d, got); payTile(d); redraw(); }
  const tick = async () => {
    if (S.item !== d) return;
    if (!document.hidden) try {
      const g = PAYS[key];
      if (!g || g.note) { delete PAYS[key]; const a = await askPay(key); if (S.item === d && takePay(d, a)) { payTile(d); redraw(); } }
      else {
        const {now} = await getJSON(`/api/buy-level?now=1&key=${encodeURIComponent(g.ck && !key.includes("|") ? `${key}|${g.ck}` : key)}`);
        g.live.push(now);
        if (S.item === d) { takePay(d, g); payTile(d); redraw(); }
      }
    } catch (e) { /* (the next one's) */ }
    if (S.item === d) payTimer = setTimeout(tick, PAY_EVERY);
  };
  payTimer = setTimeout(tick, PAY_EVERY);
}
// (a held item's line and tile are the formula's, as any item's (owner, 2026-12-21); what we really pay for it, the held
//  share of the blend, is said beside them)
const heldNote = d => `held item: we really pay ${each(d.payHeld[0])} (${fmt(100 * d.payHeld[0] / d.payHeld[1])}% of the fair ${each(d.payHeld[1])}), not this line`;
function payTile(d) {
  const p = d.payNow, el = $("#paytile");
  if (el && el.dataset.line) el.innerHTML = `· we'd pay now <b style="color:var(--ink)">${p[1] > 0 ? each(p[1]) : "no buy"}</b> (${payWhy(p, d.payRule)})${d.payHeld ? ` · ${heldNote(d)}` : ""}`;
  else if (el) el.innerHTML = `<b>We'd pay now</b><span>${p[1] > 0 ? each(p[1]) : "no buy"}</span>
    <div class="muted" style="font-size:12px;padding:0">${payWhy(p, d.payRule)}${d.payLabel ? `<br><span title="${esc(d.payLabel)}">for its most-sold copy (${esc(d.payLabel.split(", ").pop())})</span>` : ""}${d.payNote ? `<br>${esc(d.payNote)}` : ""}${d.payHeld ? `<br>${heldNote(d)}` : ""}</div>`;
}

// ---------- the chart: inline SVG, redrawn on resize ----------
function quantile(a, p) { if (!a.length) return NaN; const s = [...a].sort((x, y) => x - y), i = (s.length - 1) * p, lo = Math.floor(i);
  return s[lo] + (s[Math.min(lo + 1, s.length - 1)] - s[lo]) * (i - lo); }
function logTicks(lo, hi) {
  const out = [];
  for (let k = Math.floor(Math.log10(lo)); k <= Math.ceil(Math.log10(hi)); k++)
    for (const m of [1, 2, 5]) { const v = m * 10 ** k; if (v >= lo && v <= hi) out.push(v); }
  return out.length >= 3 ? out : linTicks(lo, hi);
}
function linTicks(lo, hi) {
  const raw = (hi - lo) / 5, mag = 10 ** Math.floor(Math.log10(raw)), st = [1, 2, 2.5, 5, 10].map(x => x * mag).find(x => x >= raw);
  const out = []; for (let v = Math.ceil(lo / st) * st; v <= hi + 1e-9; v += st) out.push(+v.toPrecision(12)); return out;
}
let marks = [];
// The y range fits the item: the 2nd-98th percentile of its sales on the chart (without sales: of its quotes), the fair
// band and our trades, with 10% padding (in log10 when the scale is log). Points outside are pinned to the top or bottom
// edge. "All points": the same range extended down to every quote and sale below it, not up (owner, 2026-10-17).
function yRange(q, s, fair, ours, all, log) {
  const sp = s.map(p => p[2]).filter(v => v > 0), qp = q.map(p => p[1]).filter(v => v > 0);
  // (S.quotesInRange, the Variants tab and an item never seen sold: the offers count too, except a joke ask over 3x
  // the median sale; without sales, the median offer)
  const mid = quantile(sp.length ? sp : qp, .5), base = S.quotesInRange ? [...sp, ...qp.filter(v => v <= 3 * mid)] : sp.length ? sp : qp, vals = [...ours, ...fair.flatMap(p => [p[2], p[3]])].filter(v => v > 0);
  if (base.length) vals.push(...(base.length < 5 ? [Math.min(...base), Math.max(...base)] : [quantile(base, .02), quantile(base, .98)]));
  let lo = Math.min(...vals), hi = Math.max(...vals);
  if (all) lo = [...qp, ...sp].reduce((m, v) => v < m ? v : m, lo);
  if (!isFinite(lo) || !isFinite(hi)) { lo = 1; hi = 10; }
  if (log) {
    let a = Math.log10(lo), b = Math.log10(hi);
    if (b - a < 0.04) { const c = (a + b) / 2; a = c - 0.02; b = c + 0.02; }   // at least ±5% around a flat price
    const pd = (b - a) * 0.1; return [10 ** (a - pd), 10 ** (b + pd)];
  }
  if (hi - lo < hi * 0.1) { const c = (lo + hi) / 2; lo = c * 0.95; hi = c * 1.05; }
  const pd = (hi - lo) * 0.1; return [Math.max(0, lo - pd), hi + pd];
}
function drawChart(d) {
  const el = $("#chart"), W = Math.max(300, el.clientWidth), H = S.h || (W < 600 ? 300 : 400);   // (S.h: an embed's own)
  const M = {l: 50, r: 10, t: 10, b: 26}, pw = W - M.l - M.r, ph = H - M.t - M.b;
  const [w0, w1] = S.meta.window_ms, x0 = S.ctx ? S.meta.context_ms : w0, x1 = w1 + (w1 - x0) * 0.01;
  const inX = t => t >= x0 && t <= x1;
  // equipment (d.eq, owner 2026-10-11): each point's copy factor cf, and pr 0: not priced (parallel lists to d.q and d.s);
  // with S.adj (Stat-adjusted) a point is drawn at its typical copy's price (price / factor), comparable with the fair line
  const E = d.eq, adj = !!(E && S.adj);
  if (E && !d._eq) {
    d.q.forEach((p, i) => { p.cf = E.qf[i]; p.pr = E.qp ? E.qp[i] : 1; });
    d.s.forEach((p, i) => { p.cf = E.sf[i]; p.pr = E.sp ? E.sp[i] : 1; });
    d._eq = true;
  }
  const av = (v, cf) => adj && cf ? v / cf : v;
  // (equipment: only copies priced from 3+ identical sales are drawn, the line's data; the totals keep every copy, owner 2026-11-21)
  const q = d.q.filter(p => inX(p[0]) && p.pr !== 0), s = d.s.filter(p => inX(p[0]) && p.pr !== 0);
  // (the fair standing at the chart's left end is drawn from there: it holds until its next point, in the chart or not)
  const inside = d.fair.filter(p => p[0] >= x0 - 6e5 && p[0] <= x1), was = d.fair.filter(p => p[0] < x0 - 6e5).pop();
  const fair = was ? [[x0, ...was.slice(1)], [inside.length ? Math.max(x0, inside[0][0]) : w1, ...was.slice(1)], ...inside] : inside;
  const fairOf = t => { const p = pointAt(fair, t); return p && p[1]; };   // the fair line's value at t
  const copyNote = (cf, cd, price, t) => { if (!E) return "";
    const f = fairOf(t), cfair = cf && f ? f * cf : null;
    return `<br>copy: ${esc(cd || "stats not known")}${cf ? ` · ×${cf.toFixed(2)} the typical copy` : " · not priced by its stats"}`
      + (cfair ? `<br>copy fair ${each(cfair)} · price ${price < cfair ? `${Math.round(100 * (1 - price / cfair))}% under` : `${Math.round(100 * (price / cfair - 1))}% over`} it` : "")
      + (adj && cf ? `<br><span class="h">drawn at ${each(price / cf)} (its typical-copy price)</span>` : ""); };
  // our buy level: each point holds until the next; the one before the chart's start carries into it
  const pay = (d.pay || []).map((p, i, a) => [Math.max(p[0], x0), p[1], i + 1 < a.length ? a[i + 1][0] : p[0]]).filter(p => p[2] >= x0 && p[0] <= x1);
  // our own buys (/api/buy-level "ours": [t, price each, units, order]): never a sale and not in the fair (owner, 2026-12-10),
  // drawn as a sale's red dot whose hover says "Our buy" (owner, 2026-12-21). The scale takes those within half to twice
  // the fair then; the rest (a typo we bought: the 2,350,999 scepter) are pinned at the edge
  const mine = (d.ours || []).filter(b => inX(b[0])), nearFair = b => { const f = fairOf(b[0]); return !f || (b[1] >= f / 2 && b[1] <= 2 * f); };
  const ours = [...pay.map(p => p[1]).filter(v => v > 0), ...d.buys.filter(b => inX(b.t)).map(b => av(b.price, b.cf)), ...d.fills.filter(f => inX(f.t)).map(f => av(f.ask, f.cf)),
                ...mine.filter(nearFair).map(b => b[1])];
  const minPos = Math.min(...[...q.map(p => av(p[1], p.cf)), ...s.map(p => av(p[2], p.cf)), ...ours].filter(v => v > 0));
  const log = S.log && isFinite(minPos);
  const [lo, hi] = yRange(q.map(p => [p[0], av(p[1], p.cf)]), s.map(p => [p[0], p[1], av(p[2], p.cf)]), fair, ours, !S.robust, log);
  const X = t => M.l + (t - x0) / (x1 - x0) * pw;
  const Yr = v => log ? M.t + ph - (Math.log10(v) - Math.log10(lo)) / (Math.log10(hi) - Math.log10(lo)) * ph : M.t + ph - (v - lo) / (hi - lo) * ph;
  const Y = v => Math.max(M.t, Math.min(M.t + ph, Yr(Math.max(v, log ? lo / 10 : -Infinity))));   // clamped to the plot
  const side = v => v > hi ? 1 : v < lo ? -1 : 0;
  const pin = (x, v, fill) => { const up = side(v) > 0, y = up ? M.t + 1 : M.t + ph - 1;   // a small triangle at the edge
    return `<path d="M${f1(x - 3.5)} ${f1(up ? y + 6 : y - 6)} L${f1(x)} ${f1(y)} L${f1(x + 3.5)} ${f1(up ? y + 6 : y - 6)} Z" fill="${fill}" opacity=".75"/>`; };
  const f1 = n => n.toFixed(1);
  // (it doesn't say whether a sale was below or above fair: owner, 2026-12-15)
  const edgeText = (fv, pe, n, mu, mg, inWin) => (!inWin || S.noEdge ? "" : mu > 0 ? `<br>round trip: ${fmt(mu, 1)} of ${fmt(n)} matched ${pe < fv ? "as a buy" : `as a sell, earning ${signed(mg)}`}`
       : fv != null && pe !== fv ? "<br>not matched in a round trip" : "");
  marks = [];
  let svg = `<svg viewBox="0 0 ${W} ${H}" height="${H}" role="img" aria-label="Price over time for ${esc(d.name)}">
    <defs><clipPath id="clip"><rect x="${M.l}" y="${M.t}" width="${pw}" height="${ph}"/></clipPath></defs>`;
  // grid and axes (recessive)
  const yt = log ? logTicks(lo, hi) : linTicks(lo, hi);
  svg += yt.map(v => `<line x1="${M.l}" x2="${W - M.r}" y1="${f1(Yr(v))}" y2="${f1(Yr(v))}" stroke="var(--line)"/>
    <text x="${M.l - 6}" y="${f1(Yr(v) + 4)}" text-anchor="end">${short(v)}</text>`).join("");
  // (from 24 h on: steps of whole days and a date alone, so that a month's labels don't run together)
  const hour = 36e5, span = (x1 - x0) / hour, stepH = [1, 2, 3, 6, 12, 24, 48, 96, 168].find(h => span / h <= pw / 64) || 336;
  const t0 = new Date(x0); t0.setMinutes(0, 0, 0);
  let lastDay = null;
  for (let t = t0.getTime(); t <= x1; t += hour) {
    const dt = new Date(t);
    if (t < x0 || (stepH < 24 ? dt.getHours() % stepH : dt.getHours() || Math.round((t - dt.getTimezoneOffset() * 6e4) / 864e5) % (stepH / 24))) continue;
    const date = dt.toLocaleDateString(undefined, {month: "short", day: "numeric"});
    const day = dt.toDateString(), lab = stepH >= 24 ? date : day !== lastDay ? `${date} ${hm(t)}` : hm(t);
    lastDay = day;
    svg += `<line x1="${f1(X(t))}" x2="${f1(X(t))}" y1="${M.t}" y2="${M.t + ph}" stroke="var(--line)" stroke-dasharray="2 3"/>
      <text x="${f1(X(t))}" y="${H - 8}" text-anchor="middle">${lab}</text>`;
  }
  if (S.ctx) svg += `<rect x="${M.l}" y="${M.t}" width="${f1(X(w0) - M.l)}" height="${ph}" fill="var(--chip)" opacity=".55"/>
    <line x1="${f1(X(w0))}" x2="${f1(X(w0))}" y1="${M.t}" y2="${M.t + ph}" stroke="var(--muted)" stroke-dasharray="4 3"/>
    ${S.meta.windows ? "" : `<text x="${f1(X(w0) + 4)}" y="${M.t + 12}">test window</text>`}`;
  (S.meta.windows || []).forEach((w, i) => {   // the Scalp tab's windows: every other one shaded, each labelled
    const xa = X(Math.max(w.start_ms, x0)), xb = X(Math.min(w.end_ms, x1));
    if (xb <= xa) return;
    if (i % 2 === 0) svg += `<rect x="${f1(xa)}" y="${M.t}" width="${f1(xb - xa)}" height="${ph}" fill="var(--fair)" opacity=".05"/>`;
    if (i) svg += `<line x1="${f1(xa)}" x2="${f1(xa)}" y1="${M.t}" y2="${M.t + ph}" stroke="var(--muted)" stroke-dasharray="4 3"/>`;
    svg += `<text x="${f1(xa + 4)}" y="${M.t + 12}">${esc(w.label)}</text>`;
  });
  svg += `<g clip-path="url(#clip)">`;
  // fair band (the line itself is drawn after the points, which hid it: owner 2026-10-17)
  const fairPts = fair.map(p => `${f1(X(p[0]))},${f1(Y(p[1]))}`).join(" ");
  if (fair.length) {
    const up = fair.map(p => `${f1(X(p[0]))},${f1(Y(p[3]))}`), dn = fair.map(p => `${f1(X(p[0]))},${f1(Y(p[2]))}`).reverse();
    svg += `<polygon points="${up.join(" ")} ${dn.join(" ")}" fill="var(--band)"/>`;
  }
  // the hovered mark's time window (a first-sight sale back to its sold-after, a fill back to its sale's)
  svg += `<line id="hl" stroke-width="2" visibility="hidden"/>`;
  // quotes
  svg += q.map(p => { const v = av(p[1], p.cf), x = X(p[0]), y = Y(v);
    marks.push({x, y, r: 2, html: `<span class="h">Quote: ${each(p[1])} × ${fmt(p[2])}, seen ${when(p[0])}</span>`});
    return side(v) ? pin(x, v, "var(--quote)") : `<circle cx="${f1(x)}" cy="${f1(y)}" r="2.4" fill="var(--quote)" opacity=".7"/>`; }).join("");
  // sales: filled = seen happening (sold, partial), hollow = sold on first sight; our own stores' a diamond, and with our
  // buys over the lines (owner, 2026-12-28: "I'm not seeing our sales": hollow dots like anyone's, one under the fair line)
  const sale = p => { const [t, sa, pe, n, k, fv, , mu = 0, mg = 0] = p, v = av(pe, p.cf), x = X(t), y = Y(v), first = k === "f" || k === "pf" || S.hollow, own = oursSold(p);
    marks.push({x, y, r: own ? 5 : 4, span: first && sa ? [X(sa), x, y, "var(--sale)"] : null,
      html: `<span class="h">${own ? "Our sale" : "Sale"}: ${each(pe)} × ${fmt(n)}, seen ${when(t)}</span>${edgeText(fv, pe, n, mu, mg, t >= w0)}`});
    if (side(v)) return pin(x, v, own ? OURS_FILL : "var(--sale)");
    return (own ? `<path d="M${f1(x)} ${f1(y - 5.5)} L${f1(x + 5.5)} ${f1(y)} L${f1(x)} ${f1(y + 5.5)} L${f1(x - 5.5)} ${f1(y)} Z" fill="${OURS_FILL}" stroke="var(--panel)" stroke-width="1"/>`
      : `<circle cx="${f1(x)}" cy="${f1(y)}" r="3.6" ${first ? `fill="var(--panel)" stroke="var(--sale)" stroke-width="0.9"` : `fill="var(--sale)" stroke="var(--panel)" stroke-width="1"`}/>`)
      + (S.rings && mu > 0 ? `<circle cx="${f1(x)}" cy="${f1(y)}" r="6.5" fill="none" stroke="var(--ink)" stroke-width="0.8" opacity=".45"/>` : ""); };   // (no sale is crossed out: every one counts, owner 2026-10-17)
  svg += s.filter(p => !oursSold(p)).map(sale).join("");
  const over = s.filter(oursSold).map(sale).join("") + mine.map(([t, pe, n]) => { const x = X(t), y = Y(pe);
    marks.push({x, y, r: 4, html: `<span class="h">Our buy: ${each(pe)} × ${fmt(n)}, ${when(t)}</span>`});
    if (side(pe)) return pin(x, pe, "var(--sale)");
    return `<circle cx="${f1(x)}" cy="${f1(y)}" r="3.6" fill="var(--sale)" stroke="var(--panel)" stroke-width="1"/>`; }).join("");
  // (our asks per lot are not drawn: they covered everything (owner, 2026-10-11); the trades table below the chart lists them)
  // our fills: diamonds
  svg += d.fills.filter(f => inX(f.t)).map(f => { const x = X(f.t), y = Y(av(f.ask, f.cf));
    marks.push({x, y, r: 5, span: f.sale_after ? [X(f.sale_after), x, y, "var(--fill)"] : null,
      html: `<b>Our fill</b> ${fmt(f.units, 2)} × ${each(f.ask)} · lot ${esc(f.lot)}<br>fair ${each(f.fair_chart)} · our edge ${signed(f.edge)} · P&amp;L ${signed(f.pnl)}${f.k == null ? "" : `<br>k = ${fmt(f.k)} cheaper offers · p(k) ${pct(f.p_fill)} of the sale's units`}<br>
      ${E && f.cf ? `<br>our copy ×${f.cf.toFixed(2)} the typical copy${adj ? ` · drawn at ${each(f.ask / f.cf)}` : ""}` : ""}
      <br><span class="h">credited ${when(f.t)} (${esc(KIND[f.kind] || f.kind || "")})${f.sale_after ? `<br>sale's sold-after ${when(f.sale_after)}` : ""}</span>`});
    return `<path d="M${f1(x)} ${f1(y - 6)} L${f1(x + 6)} ${f1(y)} L${f1(x)} ${f1(y + 6)} L${f1(x - 6)} ${f1(y)} Z" fill="var(--fill)" stroke="var(--panel)" stroke-width="1.5"/>`; }).join("");
  // our buys: green triangles
  const runFair = S.meta.run_fair_model, sameFair = !runFair || runFair === S.meta.fair_model;
  svg += d.buys.filter(b => inX(b.t)).map(b => { const x = X(b.t), y = Y(av(b.price, b.cf));
    marks.push({x, y, r: 6, html: `<b>Our buy</b> ${fmt(b.units, 1)} × ${each(b.price)} · lot ${esc(b.lot)}<br>
      fair ${each(b.fair_chart)}${sameFair ? "" : ` (run's ${esc(runFair)}: ${each(b.fair)})`} · threshold ${each(b.threshold)}<br>
      next best ${each(b.next_best)} · planned ask ${each(b.planned_ask)}<br>our edge ${signed(b.edge)} · lot P&amp;L ${signed(b.lot_pnl)}${E ? copyNote(b.cf, b.stats, b.price, b.t) : ""}<br><span class="h">${when(b.t)}</span>`});
    return `<path d="M${f1(x)} ${f1(y - 7)} L${f1(x + 6.5)} ${f1(y + 5)} L${f1(x - 6.5)} ${f1(y + 5)} Z" fill="var(--buy)" stroke="var(--panel)" stroke-width="1.5"/>`; }).join("");
  // the fair line over everything, with a dark outline so it reads over the points
  if (fair.length) svg += `<polyline points="${fairPts}" fill="none" stroke="var(--panel)" stroke-width="5" stroke-linejoin="round"/>
    <polyline points="${fairPts}" fill="none" stroke="var(--fair)" stroke-width="2" stroke-linejoin="round"/>`;
  // our buy level, a step line broken where we wouldn't buy (asked for beside the item's data: askPay)
  const runs = [];
  let run = null;
  for (const [t, v, end] of pay) {
    if (!(v > 0)) { run = null; continue; }
    if (!run) runs.push(run = []);
    run.push(`${f1(X(t))},${f1(Y(v))}`, `${f1(X(Math.min(end, x1)))},${f1(Y(v))}`);
  }
  for (const [c, w] of [["var(--panel)", 5], ["var(--buy)", 2]])
    svg += runs.map(r => `<polyline points="${r.join(" ")}" fill="none" stroke="${c}" stroke-width="${w}" stroke-linejoin="round" stroke-linecap="round"/>`).join("");
  svg += `${over}</g><rect x="${M.l}" y="${M.t}" width="${pw}" height="${ph}" fill="none" stroke="var(--line)"/>
    <line id="cross" y1="${M.t}" y2="${M.t + ph}" stroke="var(--muted)" stroke-width="1" visibility="hidden"/>
    <line id="crossy" x1="${M.l}" x2="${W - M.r}" stroke="var(--muted)" stroke-width="1" stroke-dasharray="3 3" visibility="hidden"/></svg><div id="tip"></div>`;
  el.innerHTML = svg;
  // hover / tap: the nearest mark within reach (its window drawn while hovered), and the fair line at the cursor's time
  const sv = el.querySelector("svg"), tip = $("#tip"), cross = el.querySelector("#cross"), crossy = el.querySelector("#crossy"), hl = el.querySelector("#hl");
  // (the price at the cursor's height, the inverse of Yr: owner, 2026-12-15)
  const priceAt = py => { const k = (M.t + ph - py) / ph;
    return log ? 10 ** (Math.log10(lo) + k * (Math.log10(hi) - Math.log10(lo))) : lo + k * (hi - lo); };
  const hide = () => { tip.style.display = "none"; [cross, crossy, hl].forEach(l => l.setAttribute("visibility", "hidden")); };
  const move = e => {
    const rc = sv.getBoundingClientRect(), k = W / rc.width, px = (e.clientX - rc.left) * k, py = (e.clientY - rc.top) * k;
    if (px < M.l || px > W - M.r || py < M.t || py > M.t + ph) return hide();
    let best = null, bd = 14 * k;
    for (const m of marks) { const dd = Math.hypot(m.x - px, m.y - py) - m.r; if (dd < bd) { bd = dd; best = m; } }
    if (best && best.span) {
      const [xa, xb, y, c] = best.span;
      Object.entries({x1: xa, x2: xb, y1: y, y2: y, stroke: c, opacity: .55}).forEach(([a, v]) => hl.setAttribute(a, v));
      hl.setAttribute("visibility", "visible");
    } else hl.setAttribute("visibility", "hidden");
    const t = x0 + (px - M.l) / pw * (x1 - x0), f = fairOf(t);
    cross.setAttribute("x1", px); cross.setAttribute("x2", px); cross.setAttribute("visibility", "visible");
    crossy.setAttribute("y1", py); crossy.setAttribute("y2", py); crossy.setAttribute("visibility", "visible");
    // (owner, 2026-12-17: the Fair and Bid numbers white and bold, the cursor's price and time gray; a sale above them, without
    //  "sold on first sight" or other descriptors)
    const pp = pointAt(d.pay, t), row = (name, v) => `<span class="h">${name}:</span> <b>${v}</b><br>`;
    tip.innerHTML = (best ? best.html + "<br>" : "") + row("Fair", each(f)) + row("Bid", !pp ? "–" : pp[1] > 0 ? each(pp[1]) : "no buy")
      + `<span class="h">Cursor: ${fmt(Math.round(priceAt(py)))}<br>${when(t)}</span>`;
    // (measured at the left, its full width: near the right edge it shrinks to a column of words. Kept inside the chart: it
    //  hung out of the Buyers tab's embedded one; owner, 2026-12-17)
    tip.style.display = "block"; tip.style.left = "0px";
    const tx = (e.clientX - rc.left), ty = (e.clientY - rc.top), tw = tip.offsetWidth, th = tip.offsetHeight;
    tip.style.left = Math.max(0, Math.min(rc.width - tw, tx + 12)) + "px";
    tip.style.top = Math.max(0, Math.min(rc.height - th, ty - th - 12 >= 0 ? ty - th - 12 : ty + 16)) + "px";
  };
  sv.addEventListener("pointermove", move);
  sv.addEventListener("pointerdown", move);
  sv.addEventListener("pointerleave", hide);
}
let rz;
window.addEventListener("resize", () => { clearTimeout(rz); rz = setTimeout(() => S.item && $("#chart") && drawChart(S.item), 150); });
document.addEventListener("keydown", e => {
  if (e.target.tagName === "INPUT" || e.target.tagName === "SELECT") return;
  if (e.key === "ArrowDown") { e.preventDefault(); step(1); }
  if (e.key === "ArrowUp") { e.preventDefault(); step(-1); }
});
