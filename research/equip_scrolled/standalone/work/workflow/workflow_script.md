# The multi-agent search that was started and stopped (2026-11-17)

Stopped about 40 minutes in: it scored formulas on held-out items and banned anything learned per item, which is not the
owner's check, and it aimed at a few points where the gap was 3x. Two of its seven researchers had started
(`tree/`, `cost/`). Kept for the record.

```js
export const meta = {
  name: 'standalone-equip-formula-explore',
  description: 'Seven independent formulations of a standalone equipment price formula on one shared data set and scorer; each competitive one is then re-run, audited and simplified by a skeptic',
  phases: [
    { title: 'Explore', detail: 'one agent per formulation angle, same data and scorer' },
    { title: 'Stress-test', detail: 'a skeptic re-runs, audits for rule breaks, and strips each formula to its simplest form' },
  ],
}

const HERE = '<the session's scratch folder>'
const PY = 'nice -n 10 /home/richard/MapleMarket/.venv-research/bin/python'

const COMMON = `You are one of several researchers, each working alone on a different angle of the same problem: a STANDALONE price formula for MapleStory equipment copies.

FIRST read ${HERE}/BRIEF.md completely (the owner's request, the rules on what a formula may use, how it is scored, the bar, what is already measured, every column). Then read ${HERE}/std.py (the shared data loader and the one scorer) and the two reference candidates ${HERE}/cand_tree.py and ${HERE}/cand_roll.py. Do not edit any of those or the .pkl files.

Run python as: ${PY} <script>   (one process at a time; this PC also runs the game and the scraper: keep each run under about 2 minutes and 1 GB; no multiprocessing).
Score a candidate file with: ${PY} ${HERE}/std.py <your folder>/cand_<angle>_<variant>.py   (prints the standard evaluation, writes ${HERE}/results/<file name>.json).

Do not read other agents' folders or their results: your value is an independent view. Do not touch /home/richard/MapleMarket (read only), git, the game, the scraper, the website. No network.

What the owner wants, in his order of care: a formula that (1) prices a copy BY ITSELF from the item's clean price, the copy's stats and slots, and the scroll prices (no identical or nearby copies' prices), (2) is SIMPLE: few fitted numbers, (3) is INTUITIVE: each term models a real relationship a player would recognise, (4) has a LOW MISS. The honest number is HELD-OUT ITEMS, NC: both the price-weighted miss and the typical (median) miss. The bar to beat: cand_roll at 41.8% price-weighted / 30.6% typical / 56.5% each-equal with 33 fitted numbers; cand_tree at 42.4% / 71.9% / 112.6% with 14.

Budget your effort: roughly 25-35 minutes of work, about 10-18 evaluation runs. Look at the data before fitting (std.worst, binned medians). Prefer understanding WHY a copy sells for what it does over adding terms. Keep NOTES.md in your folder as you go (each idea, its numbers, kept or dropped and why).`

const ANGLES = [
  { key: 'tree', focus: `YOUR ANGLE: keep the option-value tree as the core and make it stand alone with the FEWEST extra numbers.
Questions to settle with data: (a) the ladder's level: the tree alone leans 13-18% low and by stat (LUK 1.4x, STR 1.3x, speed 2x, accuracy 1.4x; weapon attack right). Is there ONE principled change that fixes the level without overpricing slots-left copies (for example: the level solved with one scroll kind but continuation with the best scroll; a scroller's margin or selling fee; the ladder solved against the 60% scroll; the fair bet including the cost of copies that end worthless)? Or is one market-wide height number the honest answer? (b) the clean roll: why does the market not pay the tree's head start for a roll, except on items it scrolls, and what single rule inside the tree's logic handles it (compare with cand_roll's switch + 18-entry table)? (c) copies with failed slots and no points. (d) lam and the top rule only if the data insists; r stays 1.5 unless you have strong held-out evidence. Use std.tree(...) for variants (15 s on the sales). Aim: at or under the bar's miss with clearly fewer than 33 fitted numbers.` },
  { key: 'cost', focus: `YOUR ANGLE: replacement cost. "A copy is worth what it costs to make one at least as good": the clean copy, the scrolls and their odds, the copies wasted on the way. Try to get the whole price ladder from scroll prices and odds with NO free growth number (no r), or with one or two market-wide numbers at most (a scroller's margin, the share of the outlay a buyer pays, the resale value of failures). Work out closed forms for: a finished copy with k passes of a given scroll kind out of N slots (the expected outlay per copy at least that good, net of what the worse outcomes fetch); a copy with slots left; a copy with failed slots. For a clean roll: how rare the roll is (T.ITEM roll_* give each item's roll range) and what finding an equal copy costs. Compare your ladder with the measured one (brief, finding 4: about the same factor per step at every step count). The README's "Tried and worse" lists earlier scroll-cost formulas at 55-66% (fit.py, fit_add.py): read why they failed, then either do better or show with numbers that this family cannot reach the bar and say what it does get right.` },
  { key: 'wearer', focus: `YOUR ANGLE: the wearer's side: what a point of each stat is worth, and whether copies are substitutes across items. Questions: (a) Is there a SMALL universal description of stat value that explains both rolls and scrolled points: a few importance classes (attack and crit / main stats / accuracy and speed / defensive stats worth about nothing) instead of an 18-entry table; rolls normalised by the item's roll range (T.ITEM roll_p05 / roll_p95: an armor's main stat rolls +-1, a weapon's attack +-5, so "+1" means different things); the relation between what the market pays per point and the scroll cost per point (T.ppp), by stat and by how many steps the copy has? (b) Substitution across items of one type: do copies with the same TOTAL stats (base + roll + scrolls) and similar level sell alike whatever the item? If price is a function of (type, total attack / main stat, level, slots left) rather than of the item, that is a formula with no ladder at all; test it (T.ITEM has base stats, level, job; ITEM["b_med"] is flagged, for cross-item comparison only). The owner's own hypothesis: a top item of its type and level band behaves differently from a bottom one. (c) Whatever survives: write it as a standalone candidate (it may fall back on T.F_tree where your model has nothing to say) and score it.` },
  { key: 'regime', focus: `YOUR ANGLE: who sets the price of a copy, a scroller or a wearer, and the simplest rule that tells. Measured so far (brief, finding 2): a clean copy's roll carries scroll-ladder money only on items the market scrolls (Work Gloves, Emerald Earrings, Napoleon capes, top weapons); elsewhere it is worth about 1.0-1.5x the clean price. cand_roll switches on a flagged count (share of the item's copies scrolled in that stat under 5%) and an 18-entry table. Find something simpler and more fundamental: (a) what makes an item a scrolling base, from FUNDAMENTALS only (level, job, type, base stats rank among same-type items, clean price against the scroll's price, slots): can a rule without the flagged counts match the counts' accuracy? Test the owner's "top item of its type" hypothesis directly. (b) is the switch better continuous (a blend by the share) than a cut-off; which share (any stat / this stat) and smoothing; (c) does the same regime idea also explain scrolled copies with failures or defense points (finding 6), (d) on the wearer side, replace the 18-entry roll table with something of 1-4 numbers (stat classes, roll range normalisation, scroll price per point). Deliver a candidate built on T.F_tree (or std.tree) plus your rule, with clearly fewer fitted numbers than cand_roll, and say exactly which flagged inputs it uses.` },
  { key: 'shape', focus: `YOUR ANGLE: let the data draw the function before any theory. Step 1, a CEILING: build a flexible model on allowed inputs only (numpy / scipy: additive binned effects, nearest neighbours in a feature space, piecewise fits; NOT keyed by item) and score it on held-out items with the standard harness. That tells everyone how much signal the allowed inputs hold at all: if a flexible model reaches X% on held-out items, no simple formula will do better than about X. Step 2, the drivers: for each kind of copy (finished, slots left, clean unusual, no points) make text tables of the median log price (and of the residual against T.F_tree and against T.b) by the candidate drivers and their pairs: points in steps (T.tree_E, T.E_dearest), share of the perfect copy, the scroll cost of the points (points x T.ppp), the clean price, slots and slots used, level, type, the stat, the market's scrolled share (flagged). Which 3-5 drivers carry the signal, and with what functional form (log-linear, power law, threshold)? Step 3: write the smallest closed form that gets close to your ceiling, as a standalone candidate. Report the ceiling, the drivers, the forms, and what the tree gets structurally wrong and right.` },
  { key: 'quotes', focus: `YOUR ANGLE: the evidence, not the structure: use the listed copies (182k, five times the sales) in the fit. fit() may take a third argument Q (the listed copies, with asks visible for training rows). Ideas: an ask sits above fair value (the median ask is 1.23x today's formula); a copy seen unsold for a day at a price says fair is not far above it (hours_listed, sold_later); a copy that sold later is a hit near its price; the lowest of several asks for the same kind of copy is close to the market. Build an objective that mixes exact sale prices with these one-sided or noisy observations (for example an asymmetric loss on asks, or sales plus pseudo-observations from ask floors), and test honestly whether it improves HELD-OUT SALES scores and the quotes check, especially where sales are thin: slots left, high step counts, defense and other rarely scrolled stats, clean rolls on thinly traded items. Also use the asks to MEASURE what the sales cannot: the ladder at rare step counts, roll values, what open slots are worth. Start from T.F_tree / std.tree or any simple structure with a handful of numbers (a height per stat class, a roll rule, a slots rule) and let the asks pin them down. Report which numbers the asks changed and whether held-out sales got better.` },
  { key: 'slots', focus: `YOUR ANGLE: open slots and failed slots: the owner's stated priority ("scrolled slots still open"). Today: slots-left copies miss by 39% price-weighted and 78% each-equal (identical copies miss each other by 26% / 38%: the floor); copies with failed slots and no points by 56%. Find from the data how buyers really value (a) an open slot on a copy that already has points, as a function of the points on it, the slots used and failed so far, the scroll prices and the item; (b) a copy with failed slots: is it the tree's continuation value, or the copy as it is plus a simple premium per open slot, or a discount per failed slot beyond the tree (buyers shun half-failed copies)? (c) the plain value (a used-up copy with nothing gained): the tree uses a measured share of the clean price per type (12 numbers: Outfit 0.36, Earrings 0.22, Hat 0.64, Gloves 0.83, others 0.74): can one or two numbers, or the scroll economics, replace the table? Compare the tree's V(E, L) against simple closed forms on the slots-left and no-points sales AND on the listed copies with slots left (5,537 with a clean price: far more than the 935 sales). Deliver a standalone candidate (the tree or anything else for finished copies; your rule for open and failed slots) and report the slots-left and no-points numbers beside the bar's.` },
]

const NUM = { type: 'number' }
const CAND = {
  type: 'object',
  properties: {
    file: { type: 'string', description: 'absolute path of your best candidate file (scored with std.py)' },
    simplest_file: { type: 'string', description: 'absolute path of a simpler variant you would also defend, or the same path' },
    formula: { type: 'string', description: 'the formula in plain text, complete enough for someone else to re-implement it exactly' },
    n_params: { type: 'integer', description: 'fitted numbers, counted honestly (every table entry, every constant you chose by looking at the data)' },
    params: { type: 'array', items: { type: 'object', properties: { name: { type: 'string' }, value: { type: 'string' }, meaning: { type: 'string' } }, required: ['name', 'value', 'meaning'] } },
    uses_flagged: { type: 'string', description: 'which flagged inputs it uses (the market counts, ITEM b_med), or "none"' },
    held_out_nc_pw: NUM, held_out_nc_eq: NUM, held_out_nc_med: NUM,
    held_out_clean_unusual_pw: NUM, held_out_finished_pw: NUM, held_out_slots_left_pw: NUM, held_out_no_points_pw: NUM,
    later_half_nc_pw: NUM, quotes_fb2: NUM, quotes_fb5: NUM,
    intuition: { type: 'string', description: 'why each term models a real relationship, in plain words' },
    findings: { type: 'array', items: { type: 'string' }, description: 'what you measured that others should know, each with its numbers' },
    tried_and_failed: { type: 'array', items: { type: 'string' }, description: 'idea: its numbers: why it lost' },
    weaknesses: { type: 'string', description: 'where your formula is still wrong, honestly' },
  },
  required: ['file', 'simplest_file', 'formula', 'n_params', 'params', 'uses_flagged', 'held_out_nc_pw', 'held_out_nc_eq', 'held_out_nc_med',
    'held_out_clean_unusual_pw', 'held_out_finished_pw', 'held_out_slots_left_pw', 'held_out_no_points_pw', 'later_half_nc_pw', 'quotes_fb2', 'quotes_fb5',
    'intuition', 'findings', 'tried_and_failed', 'weaknesses'],
}
const SKEPTIC = {
  type: 'object',
  properties: {
    reproduced: { type: 'boolean', description: 'the standard evaluation gives the claimed numbers (within 0.2)' },
    rule_breaks: { type: 'string', description: '"none", or exactly which rule in the brief the candidate breaks and where in the code' },
    n_params_honest: { type: 'integer' },
    flagged_inputs: { type: 'string' },
    best_file: { type: 'string', description: 'absolute path of the version you stand behind (the original, or your simplified one)' },
    best_formula: { type: 'string', description: 'that version in plain text, complete' },
    best_n_params: { type: 'integer' },
    held_out_nc_pw: NUM, held_out_nc_eq: NUM, held_out_nc_med: NUM,
    held_out_clean_unusual_pw: NUM, held_out_finished_pw: NUM, held_out_slots_left_pw: NUM, held_out_no_points_pw: NUM,
    later_half_nc_pw: NUM, quotes_fb2: NUM, quotes_fb5: NUM,
    ablations: { type: 'array', items: { type: 'object', properties: { removed: { type: 'string' }, held_out_nc_pw: NUM, held_out_nc_med: NUM, verdict: { type: 'string' } }, required: ['removed', 'held_out_nc_pw', 'held_out_nc_med', 'verdict'] } },
    robustness: { type: 'string', description: 'by fold, later half, without the top items (Work Gloves, Steel Slain, Emerald Earrings, Black Napoleon): does it still beat the bar?' },
    intuition_check: { type: 'string', description: 'which terms really model a relationship and which are curve fitting' },
    issues: { type: 'array', items: { type: 'string' } },
    verdict: { type: 'string' },
  },
  required: ['reproduced', 'rule_breaks', 'n_params_honest', 'flagged_inputs', 'best_file', 'best_formula', 'best_n_params', 'held_out_nc_pw', 'held_out_nc_eq',
    'held_out_nc_med', 'held_out_clean_unusual_pw', 'held_out_finished_pw', 'held_out_slots_left_pw', 'held_out_no_points_pw', 'later_half_nc_pw', 'quotes_fb2',
    'quotes_fb5', 'ablations', 'robustness', 'intuition_check', 'issues', 'verdict'],
}

const explorePrompt = a => `${COMMON}

${a.focus}

Your folder: ${HERE}/${a.key}/ (create it). Name candidate files cand_${a.key}_<variant>.py.

When done, return the structured result. The scores must be the numbers the standard evaluation printed for your best file (HELD-OUT ITEMS block for the held_out_* fields; "later half" block NC price-weighted; the listed-copies line for quotes_fb2 / quotes_fb5), also in ${HERE}/results/<file name>.json. If your angle turned out not to work, say so plainly and return your best attempt with its real numbers: a clear negative result with the reason is useful.`

const skepticPrompt = (a, c) => `You are a skeptic checking another researcher's STANDALONE equipment price formula. Assume it is over-built and that its numbers flatter it until you have shown otherwise.

FIRST read ${HERE}/BRIEF.md completely (the owner's request, the rules, the scorer, the bar), then ${HERE}/std.py. Do not edit those or the .pkl files. Run python as: ${PY} <script> (one process at a time, under about 2 minutes and 1 GB each; this PC also runs the game and the scraper). Do not touch /home/richard/MapleMarket (read only), git, the game, the scraper, the website. No network.

The candidate (angle "${a.key}"): ${c.file}   (its folder has NOTES.md)
Its author's claims:
${JSON.stringify({ formula: c.formula, n_params: c.n_params, params: c.params, uses_flagged: c.uses_flagged, held_out_nc_pw: c.held_out_nc_pw, held_out_nc_eq: c.held_out_nc_eq, held_out_nc_med: c.held_out_nc_med, held_out_finished_pw: c.held_out_finished_pw, held_out_slots_left_pw: c.held_out_slots_left_pw, held_out_clean_unusual_pw: c.held_out_clean_unusual_pw, later_half_nc_pw: c.later_half_nc_pw, quotes_fb2: c.quotes_fb2, quotes_fb5: c.quotes_fb5, intuition: c.intuition, weaknesses: c.weaknesses, simplest_file: c.simplest_file }, null, 1)}

Do, in your own folder ${HERE}/skeptic_${a.key}/ (copy files there; never edit the author's):
1. REPRODUCE: run the standard evaluation on the candidate file. Do the printed numbers match the claims?
2. AUDIT the code against the brief's rules: any use of a hidden or ref_ column; any parameter per item or per (item, stats); any lookup keyed by item or name; fit() using prices outside the training rows; anything from after the copy was seen; constants hard-coded after looking at all the data (those are fitted numbers and must be counted, and they make the held-out number dishonest unless fit() re-derives them from the training rows). Count the fitted numbers honestly.
3. ABLATE: remove or neutralise each term / each number one at a time (your own variant files, named cand_skeptic_${a.key}_<what>.py) and score each. A term that changes held-out NC by less than about 0.5 point price-weighted and 1 point typical is not earning its place.
4. SIMPLIFY: build the simplest version that stays within about 1 point price-weighted and 2 points typical of the full one on held-out items. Fewer numbers, plainer terms. Score it.
5. ROBUSTNESS: the five folds; the later half; held-out NC without the four biggest items (names Work Gloves, Steel Slain, Emerald Earrings, Black Napoleon: mask them out and compare with cand_roll and cand_tree on the same rows using std.score); the largest misses (std.worst) for a pattern the author missed.
6. INTUITION: for each term, would a player recognise the relationship, or is it curve fitting?

Return the structured result: the scores are those of the version you stand behind (best_file), from the standard evaluation's HELD-OUT ITEMS block, the later-half NC price-weighted, and the listed-copies line.`

const results = await pipeline(
  ANGLES,
  a => agent(explorePrompt(a), { label: `explore:${a.key}`, phase: 'Explore', schema: CAND }),
  (c, a) => {
    if (!c) return null
    const competitive = c.held_out_nc_pw <= 44.5 && c.held_out_nc_med <= 36
    if (!competitive) {
      log(`${a.key}: not competitive on held-out items (price-weighted ${c.held_out_nc_pw}%, typical ${c.held_out_nc_med}%): no stress-test`)
      return { angle: a.key, explore: c, skeptic: null }
    }
    return agent(skepticPrompt(a, c), { label: `skeptic:${a.key}`, phase: 'Stress-test', schema: SKEPTIC })
      .then(s => ({ angle: a.key, explore: c, skeptic: s }))
  },
)
return results.filter(Boolean)

```
