"""Regression checks: run the readers on saved screenshots and compare with the last accepted results
(tests/baseline.json), then check the sales rules and that no sale is counted twice.

    python regress.py                     # quick (the default): at most 5 minutes, see below
    python regress.py rows                # quick, one part (shops, sellers, tooltips, tooltip_frames, rows, titles, sales)
    python regress.py tooltips Juno       # quick, only screenshots whose path contains "Juno"
    python regress.py --full              # everything, no time limit (only when asked for a full run)
    python regress.py --accept            # also save what was checked as the new baseline

Quick runs have a hard limit of 5 minutes (REGRESS_LIMIT_S) and only test what a change can affect:
  - Each part's code is fingerprinted: the functions, classes and settings it uses, followed through
    shop_reader / font_reader / room_crawler (so a change to seller reading doesn't re-test tooltips),
    plus the template and font files it reads. A part runs only if its fingerprint changed since it
    last passed, or a previous quick run didn't get through all of it.
  - Within a part, the most telling screenshots go first (the hand-picked samples/ and failure
    screenshots, then the newest captures), and what passed under the current code is remembered
    (tests/regress_state.json), so a run cut short by the limit carries on from there next time.
  - Changes to code no part uses (room_mover, channel, review_server...) need live tests, not these.
OCR results are cached by image (ocr_cache.db), so only screenshots never seen before cost OCR time.
Differences are printed per screenshot; after confirming they're improvements, run with --accept.
"""
import ast
import collections
import glob
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import time

START = time.time()
REGRESS_LIMIT_S = 5 * 60   # hard rule: a quick run never takes longer than this
MARGIN_S = 15              # stop starting new checks this long before the limit (one check can take a while)

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ROOT, "tests"))
import no_throttle  # noqa: E402,F401  (Windows slows OCR ~8x for a background process otherwise)

import cv2  # noqa: E402

import room_crawler as rc  # noqa: E402
import shop_reader as sr  # noqa: E402
import font_reader as fr  # noqa: E402

BASELINE = os.path.join(ROOT, "tests", "baseline.json")
STATE = os.path.join(ROOT, "tests", "regress_state.json")
# Full screenshots with a tooltip open, and where the cursor was (the tooltip is found near it), and
# for some the same screen without the tooltip (cursor parked: what a scan has), which finds it exactly.
LAB = "captures/tooltip_lab/20261009_234617/"   # room 8: tooltips over the stone floor (tests/tooltip_lab_live.py)
TOOLTIP_FRAMES = {"captures/2026-10-08/failed/072529_tooltip_Roadkill_Juno.png": (490, 538),
                  "captures/2026-10-08/failed/070807_tooltip_FMHime_Squishy_Shoes.png": (562, 482),
                  **{LAB + f"s{s}_hover5.png": (525, 523, LAB + f"s{s}_ref.png") for s in range(4)},
                  LAB + "s2_hover0.png": (525, 323, LAB + "s2_ref.png")}


def rel(path):
    return os.path.relpath(path, ROOT).replace("\\", "/")


def full_frames():
    paths = (glob.glob(os.path.join(ROOT, "samples", "*.png")) + glob.glob(os.path.join(ROOT, "captures", "*", "failed", "*.png"))
             + glob.glob(os.path.join(ROOT, "captures", "*", "*", "*_room_raw.png")))   # each crawl's unmarked room
    return [p for p in paths if (im := cv2.imread(p)) is not None and im.shape[:2] == (768, 1366)]


def db_images(column):
    db = sr.open_db()   # (adds columns to databases made before they existed)
    return [p for (p,) in db.execute(f"SELECT {column} FROM scans WHERE {column} IS NOT NULL ORDER BY id") if os.path.exists(p)]


# ---------- the parts: which screenshots each checks, and how one is checked ----------

def check_shop(path):
    return [list(pt) for pt in rc.find_shops(cv2.imread(os.path.join(ROOT, path)))]


def check_seller(path):
    f = cv2.imread(os.path.join(ROOT, path))
    if "_seller.png" in path:   # a scan's saved name box
        text, guessed = fr.read_line(f, sr.FONT, guess=lambda img: "?")
        return [text, guessed == 0]
    _, seller, _, _, checked, _ = sr.read_header(f, sr.find_anchor(f))
    return [seller, checked]


def check_tooltip(path):
    is_equipment, stats, checked = sr.read_tooltip_stats(cv2.imread(os.path.join(ROOT, path)))
    return {"equipment": is_equipment, "stats": stats, "checked": checked}


def check_tooltip_frame(path):
    cx, cy, *ref = TOOLTIP_FRAMES[path]
    frame = cv2.imread(os.path.join(ROOT, path))
    found = sr.read_tooltip(frame, cx, cy, cv2.imread(os.path.join(ROOT, ref[0])) if ref else None)
    if found is None:
        return None
    line, box = found
    _, stats, checked = sr.read_tooltip_stats(box)
    out = {"box": list(box.shape[:2]), "title_line": line is not None, "stats": stats, "checked": checked}
    if ref:
        out["cursor_drawn"] = sr.cursor_drawn_at(frame, cx, cy)
    return out


def check_rows(path):
    im = cv2.imread(os.path.join(ROOT, path))
    rows = [im[k * sr.ROW_TEXT_H:(k + 1) * sr.ROW_TEXT_H] for k in range(im.shape[0] // sr.ROW_TEXT_H)]
    return [[it["item_name"], it["quantity"], it["bundle_size"], it["price"], it["sold"], it["name_checked"]]
            for it in sr.parse_rows(rows)]


def check_title(path):
    return fr.read_line(cv2.imread(os.path.join(ROOT, path)), sr.FONT)


# name: (screenshots, check, code it runs (module.function), data files it reads (globs under templates/))
PARTS = {
    "rows": (lambda: [rel(p) for p in db_images("image_path")], check_rows,
             ["shop_reader.parse_rows"], ["shop_font*.json", "digits/*"]),
    "sellers": (lambda: [rel(p) for p in full_frames() if sr.find_anchor(cv2.imread(p)) is not None]
                + [rel(p) for p in db_images("seller_image")], check_seller,
                ["shop_reader.read_header", "shop_reader.find_anchor", "font_reader.read_line"], ["shop_font*.json", "shop_buttons.png"]),
    "titles": (lambda: [rel(p) for p in db_images("title_image")], check_title,
               ["font_reader.read_line"], ["shop_font*.json"]),
    "shops": (lambda: [rel(p) for p in full_frames()], check_shop, ["room_crawler.find_shops"], ["*.png"]),
    "tooltips": (lambda: [rel(p) for p in sorted(glob.glob(os.path.join(ROOT, "captures", "**", "tooltips", "*.png"), recursive=True))],
                 check_tooltip, ["shop_reader.read_tooltip_stats"], ["tooltip*", "shop_font*.json"]),
    "tooltip_frames": (lambda: [p for p in TOOLTIP_FRAMES if os.path.exists(os.path.join(ROOT, p))], check_tooltip_frame,
                       ["shop_reader.read_tooltip", "shop_reader.read_tooltip_stats", "shop_reader.cursor_drawn_at"],
                       ["tooltip*", "shop_font*.json", "cursor_hand.png"]),
}
SALES_FILES = ["sales.py", os.path.join("tests", "test_sales_rules.py")]


# ---------- fingerprints: what code and data each part depends on ----------

MODULES = {"shop_reader": "sr", "font_reader": "fr", "room_crawler": "rc"}   # module -> the alias other modules use
_defs = {}


def definitions(module):
    """{top-level name: its source} for a module: functions, classes and assignments."""
    if module not in _defs:
        src = open(os.path.join(ROOT, module + ".py"), encoding="utf-8").read()
        out = {}
        for node in ast.parse(src).body:
            seg = ast.get_source_segment(src, node)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                out[node.name] = seg
            elif isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                for t in targets:
                    for n in ast.walk(t):
                        if isinstance(n, ast.Name):
                            out[n.id] = out.get(n.id, "") + seg + chr(10)
            elif isinstance(node, (ast.For, ast.If, ast.With)):   # module-level setup blocks
                for n in ast.walk(node):
                    if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store):
                        out[n.id] = out.get(n.id, "") + seg + chr(10)
        _defs[module] = out
    return _defs[module]


def fingerprint(roots, data_globs):
    """Hash of the source of everything the roots use (followed through the three reader modules) and
    of the data files they read."""
    seen, todo, parts = set(), [tuple(r.split(".")) for r in roots], []
    while todo:
        module, name = todo.pop()
        if (module, name) in seen or name not in definitions(module):
            continue
        seen.add((module, name))
        src = definitions(module)[name]
        parts.append(f"{module}.{name}\n{src}")
        for n in ast.walk(ast.parse(src)):
            if isinstance(n, ast.Name):
                todo.append((module, n.id))
            elif isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name):
                for other, alias in MODULES.items():
                    if n.value.id in (alias, other):
                        todo.append((other, n.attr))
    h = hashlib.sha256("\n".join(sorted(parts)).encode())
    for pattern in data_globs:
        for p in sorted(glob.glob(os.path.join(ROOT, "templates", pattern))):
            if os.path.isfile(p):
                h.update(rel(p).encode() + open(p, "rb").read())
    return h.hexdigest()[:16]


def files_fingerprint(paths):
    h = hashlib.sha256()
    for p in paths:
        h.update(open(os.path.join(ROOT, p), "rb").read())
    return h.hexdigest()[:16]


# ---------- running ----------

def priority(key):
    """Most telling first: hand-picked samples, then failure screenshots, then the newest captures."""
    kind = 0 if key.startswith("samples/") else 1 if "/failed/" in key else 2
    return (kind, "".join(chr(0x10FFFF - ord(c)) for c in key))   # (newest first: paths start with date/time)


def check_sales():
    """Sales rules on made-up scans, then: no sold row counted twice in the real history."""
    run = subprocess.run([sys.executable, os.path.join(ROOT, "tests", "test_sales_rules.py")],
                         capture_output=True, text=True, encoding="utf-8")
    failed = [line for line in run.stdout.splitlines() if line.startswith("FAIL ")]
    print(f"  sales rules: {'all pass' if not failed and 'FAILURES: 0' in run.stdout else 'FAILED'}")
    for line in failed or ([] if "FAILURES: 0" in run.stdout else [run.stdout[-500:], run.stderr[-1500:]]):
        print("    " + line)
    db = sqlite3.connect(sr.DB_PATH)
    usable = "excluded IS NULL AND complete IS NOT 0"
    twice = []
    for (seller,) in db.execute("SELECT DISTINCT seller COLLATE NOCASE FROM scans").fetchall():
        prev_sold = collections.Counter()
        for (sid,) in db.execute(f"SELECT id FROM scans WHERE seller = ? COLLATE NOCASE AND {usable} ORDER BY id", (seller,)).fetchall():
            sold = collections.Counter(db.execute(
                "SELECT item_name, price, bundle_size FROM listings WHERE scan_id = ? AND sold = 1", (sid,)).fetchall())
            counted = collections.Counter(db.execute(
                "SELECT l.item_name, l.price, l.bundle_size FROM sales s JOIN listings l ON l.id = s.listing_id "
                "WHERE s.scan_id = ? AND s.kind IN ('sold', 'sold_on_first_sight')", (sid,)).fetchall())
            newly = sold - prev_sold
            twice += [(seller, sid, key) for key, n in counted.items() if n > newly[key]]
            prev_sold = sold
    from_bad = db.execute(f"SELECT COUNT(*) FROM sales WHERE scan_id IN (SELECT id FROM scans WHERE NOT ({usable}))").fetchone()[0]
    print(f"  sold rows counted twice: {twice or 'none'}; sales from left-out scans: {from_bad}")
    return not failed and "FAILURES: 0" in run.stdout and not twice and not from_bad


def main(argv):
    accept, full = "--accept" in argv, "--full" in argv
    args = [a for a in argv if a not in ("--accept", "--full")]
    chosen = [a for a in args if a in PARTS or a == "sales"]
    match = next((a for a in args if a not in PARTS and a != "sales"), "")
    deadline = float("inf") if full else START + REGRESS_LIMIT_S - MARGIN_S
    sr.use_ocr_cache()
    baseline = json.load(open(BASELINE, encoding="utf-8")) if os.path.exists(BASELINE) else {}
    state = json.load(open(STATE, encoding="utf-8")) if os.path.exists(STATE) else {}
    ok, stopped = True, []

    # sales first: quick, and the most important
    sales_fp = files_fingerprint(SALES_FILES)
    if (not chosen or "sales" in chosen) and (full or chosen or state.get("sales") != sales_fp):
        print("sales:")
        if check_sales():
            state["sales"] = sales_fp
        else:
            ok = False
    elif not chosen or "sales" in chosen:
        print("sales: unchanged since it last passed")

    for part, (keys_of, check, roots, data) in PARTS.items():
        if chosen and part not in chosen:
            continue
        fp = fingerprint(roots, data)
        st = state.get(part, {})
        passed = set(st.get("passed", [])) if st.get("fingerprint") == fp else set()
        old = baseline.get(part, {})
        if full:
            keys = keys_of()   # everything, new screenshots included
        elif accept:
            keys = [k for k in keys_of() if k not in passed]   # new screenshots too, to add them to the baseline
        else:
            # a regression check: screenshots with an accepted result, not yet passed under this code
            # (and on this PC: captures are each PC's own)
            keys = [k for k in old if k not in passed and os.path.exists(os.path.join(ROOT, k))]
        # (accepting: the screenshots that differ from the baseline first, then new ones)
        keys = sorted((k for k in keys if match in k), key=lambda k: (k not in old, priority(k)))
        if not keys:
            print(f"{part}: {'nothing to check' if full else 'unchanged since it last passed'}")
            continue
        t, done, changed, new = time.time(), 0, [], []
        for k in keys:
            if time.time() > deadline:
                break
            now = json.loads(json.dumps(check(k)))   # (JSON round trip, so tuples and lists compare equal)
            done += 1
            if k not in old:
                new.append(k)
            elif old[k] != now:
                changed.append(k)
                print(f"  CHANGED {k}\n    was: {old[k]}\n    now: {now}")
            else:
                passed.add(k)
            if accept:
                baseline.setdefault(part, {})[k] = now
                passed.add(k)
        left = len(keys) - done
        if left:
            stopped.append(part)
        print(f"{part}: {done} checked in {time.time() - t:.1f}s; changed {len(changed)}, new {len(new)}"
              + (f"; {left} not reached (time limit; the next run carries on)" if left else ""))
        ok = ok and not changed
        state[part] = {"fingerprint": fp, "passed": sorted(passed)}

    if accept:
        with open(BASELINE, "w", encoding="utf-8") as f:
            json.dump(baseline, f, indent=0, sort_keys=True, ensure_ascii=False)
        print("baseline saved")
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=0, sort_keys=True)
    print(f"{'OK' if ok else 'DIFFERENCES FOUND'} in {time.time() - START:.0f}s"
          + (f" (time limit reached in: {', '.join(stopped)})" if stopped else ""))


if __name__ == "__main__":
    main(sys.argv[1:])
