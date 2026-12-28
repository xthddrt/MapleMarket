"""Exact reader for the pixel font the shop list uses for item names and prices.

The game draws this text with a fixed bitmap font (no blurring), so every letter is pixel-for-pixel
identical wherever it appears. Letters are separated by blank columns, except some pairs that touch
(read as one multi-letter shape). Reading = split a line into shapes and look each one up exactly.
A shape that isn't in the library makes the line unreadable (None), unless the caller passes a guess
(read_line) or which pixels are covered (read_line_hidden).

The library was learned from OCR'd rows saved in captures/ (--learn): each shape got the label OCR
gave it most often, so occasional OCR misreads were outvoted; some shapes were added by eye since.
Don't run --learn again: it writes the file anew from captures/, where no rows are saved any more
(shop_reader.SAVE_SHOP_IMAGES). New shapes in names: tools/learn_mac_font.py (PATCH_UPDATE.md, 7).
"""
import base64
import glob
import json
import os
import sys
from collections import Counter, defaultdict

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.abspath(__file__))
FONT_PATH = os.path.join(ROOT, "templates", "shop_font.json")
TOOLTIP_FONT_PATH = os.path.join(ROOT, "templates", "tooltip_font.json")   # bold, learned separately
TOOLTIP_SAMPLES = os.path.join(ROOT, "samples", "tooltips")
SPACE_GAP_KEY = "__space_gap__"   # stored in a font file when learned from its own samples
JOIN_GAP_KEY = "__join_gap__"     # stored in a font file whose letters can have 1-column splits
SPACE_AFTER_KEY = "__space_after__"   # per-letter space gap, for letters whose gaps differ
MAX_TEXT_GAP = 20                 # no gap inside a name is wider than this
INK_DIFF = 40      # a pixel is ink if it's this much darker than the line's background
SPACE_GAP = 3      # blank columns between letters: 1-2 inside a word, 3+ between words
MAX_LIGATURE = 4   # most letters align gives one touching shape


def ink_mask(line):
    gray = cv2.cvtColor(line, cv2.COLOR_BGR2GRAY).astype(int)
    return (np.median(gray) - gray) > INK_DIFF


def split_shapes(ink, join_gap=0, max_gap=MAX_TEXT_GAP):
    """(start, end) column ranges of shapes separated by blank columns. Shapes only join_gap
    columns apart are one shape (in the bold font, letters like "h" have a 1-column split).
    Anything after a gap wider than max_gap isn't part of the text (e.g. a border remnant); None:
    no limit (shop titles: their box has no border remnant, and text after a wide gap is part of
    the title)."""
    cols = ink.any(axis=0)
    runs, x = [], 0
    while x < len(cols):
        if cols[x]:
            start = x
            while x < len(cols) and cols[x]:
                x += 1
            if runs and max_gap is not None and start - runs[-1][1] > max_gap:
                break
            if runs and start - runs[-1][1] <= join_gap:
                runs[-1] = (runs[-1][0], x)
            else:
                runs.append((start, x))
        else:
            x += 1
    return runs


def shape_key(ink, start, end):
    return f"{end - start}:" + base64.b64encode(np.packbits(ink[:, start:end])).decode()


def load_font(path=FONT_PATH):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {}


def fix_capital_i(text):
    """Lowercase l and capital I are the same shape in this font, and the library stores it as
    "l". It's a capital I at the start of a word ("Iron", "Intermediate") or inside an all-caps
    word ("INT"); otherwise a lowercase l."""
    chars = list(text)
    for i, c in enumerate(chars):
        if c != "l":
            continue
        prev = chars[i - 1] if i else " "
        nxt = chars[i + 1] if i + 1 < len(chars) else " "
        if not prev.isalnum() or (prev.isupper() and (nxt.isupper() or not nxt.isalnum())):
            chars[i] = "I"
    return "".join(chars)


def wide_gap_spaces(gap):
    """How many spaces a blank gap wider than MAX_TEXT_GAP stands for. In shop titles one space
    leaves 4-5 blank columns and each further space ~3 more (gaps of 4-5, 7-8, 10-11, 14 columns in
    the 2026-10-09 titles), e.g. scan 305's "TOWN SCROLLS", 47 columns, "<3": 15 spaces."""
    return max(1, 1 + round((gap - 4.5) / 3))


def read_line(line, font, guess=None, max_gap=MAX_TEXT_GAP):
    """The text on one line, or None if any shape on it isn't in the library. With guess (a
    function from a shape's image to text), unknown shapes are guessed instead and the result is
    (text, number of guessed shapes). max_gap: see split_shapes; with None, text after a gap wider
    than MAX_TEXT_GAP is kept, after a run of spaces as wide as the gap (wide_gap_spaces)."""
    ink = ink_mask(line)
    space_gap = font.get(SPACE_GAP_KEY, SPACE_GAP)
    space_after = font.get(SPACE_AFTER_KEY, {})   # some letters (e.g. "M") leave a wider gap
    out, prev_end, guessed = [], None, 0
    for start, end in split_shapes(ink, font.get(JOIN_GAP_KEY, 0), max_gap):
        label = font.get(shape_key(ink, start, end))
        if label is None:
            if guess is None:
                return None
            label, guessed = guess(line[:, start:end]) or "?", guessed + 1
        if prev_end is not None and start - prev_end > MAX_TEXT_GAP:
            out.append(" " * wide_gap_spaces(start - prev_end))
        elif prev_end is not None and start - prev_end >= space_after.get(out[-1][-1], space_gap):
            out.append(" ")
        out.append(label)
        prev_end = end
    text = fix_capital_i("".join(out))
    return (text, guessed) if guess is not None else text


_BITMAPS = {}   # (id(font), rows) -> {width: [(bitmap, text)]}


def _bitmaps(font, width, rows):
    """Library shapes of this width drawn on lines this many rows tall (the library also has shapes
    from shorter lines, e.g. prices), as boolean bitmaps."""
    cache = _BITMAPS.setdefault((id(font), rows), {})
    if not cache:
        for k, t in font.items():
            if not k.startswith("__"):
                w = int(k.split(":")[0])
                bits = np.unpackbits(np.frombuffer(base64.b64decode(k.split(":", 1)[1]), np.uint8))
                if len(bits) == -(-rows * w // 8) * 8:   # packbits pads to whole bytes
                    cache.setdefault(w, []).append((bits[:rows * w].reshape(rows, w).astype(bool), t))
    return cache.get(width, [])


def read_line_hidden(line, hidden, font):
    """Like read_line, for a line partly covered by something (hidden: True where a pixel is covered,
    so its ink can't be seen). A shape not in the library is read as the one library shape of the same
    width that has ink everywhere this one does and differs only where it's covered; if no shape or
    more than one fits, the line is unreadable (None). Returns (text, shapes read through cover)."""
    ink = ink_mask(line)
    space_gap = font.get(SPACE_GAP_KEY, SPACE_GAP)
    space_after = font.get(SPACE_AFTER_KEY, {})
    out, prev_end, repaired = [], None, 0
    for start, end in split_shapes(ink, font.get(JOIN_GAP_KEY, 0)):
        label = font.get(shape_key(ink, start, end))
        if label is None:
            seen, cover = ink[:, start:end], hidden[:, start:end]
            fits = {t for bitmap, t in _bitmaps(font, end - start, ink.shape[0])
                    if not (seen & ~bitmap).any() and not (bitmap & ~seen & ~cover).any()}
            if len(fits) != 1 or not cover.any():
                return None
            label, repaired = fits.pop(), repaired + 1
        if prev_end is not None and start - prev_end >= space_after.get(out[-1][-1], space_gap):
            out.append(" ")
        out.append(label)
        prev_end = end
    return fix_capital_i("".join(out)), repaired


COVER_REACH = 8   # a letter wholly covered just beyond the visible text could be this many columns out


def cover_is_harmless(line, hidden, font):
    """False if something covering part of the line (hidden: True where a pixel is covered) may
    have changed what the line reads as. A cover only removes ink, so a covered letter can read
    exactly as another letter (h as n, d as a, i as l); read_line doesn't know. Harmless only if
    every shape with covered pixels is the one library shape of its width that fits what shows
    (as read_line_hidden requires), and no covered pixel is in a gap between shapes or within
    COVER_REACH columns beyond the text, where a letter, or the part of one that would make it
    wider, could be hidden whole."""
    ink = ink_mask(line)
    covered_cols = hidden.any(axis=0)
    if not covered_cols.any():
        return True
    runs = split_shapes(ink, font.get(JOIN_GAP_KEY, 0))
    if not runs:
        return False
    in_shape = np.zeros(len(covered_cols), bool)
    for start, end in runs:
        in_shape[start:end] = True
        cover = hidden[:, start:end]
        if not cover.any():
            continue
        seen = ink[:, start:end]
        fits = {t for bitmap, t in _bitmaps(font, end - start, ink.shape[0])
                if not (seen & ~bitmap).any() and not (bitmap & ~seen & ~cover).any()}
        if len(fits) != 1:
            return False
    lo, hi = max(0, runs[0][0] - COVER_REACH), min(len(covered_cols), runs[-1][1] + COVER_REACH)
    return not (covered_cols[lo:hi] & ~in_shape[lo:hi]).any()


# ---------- learning ----------

def align(keys, letters, singles):
    """Split letters across shapes: a shape known as a single letter must match it; any other shape
    takes 2..MAX_LIGATURE letters. Returns {shape: letters} for the multi-letter shapes, or None
    if there's no way (or more than one way) to line them up."""
    n, m = len(keys), len(letters)
    ways = {(n, m): [{}]}

    def solve(i, j):
        if (i, j) in ways:
            return ways[(i, j)]
        found = []
        if i < n and j < m:
            known = singles.get(keys[i])
            if known is not None:
                if known == letters[j]:
                    found += solve(i + 1, j + 1)
            else:
                for k in range(2, MAX_LIGATURE + 1):
                    for rest in solve(i + 1, j + k) if j + k <= m else []:
                        found.append({**rest, keys[i]: letters[j:j + k]})
        ways[(i, j)] = found[:2]   # 2 is enough to know it's ambiguous
        return ways[(i, j)]

    result = solve(0, 0)
    return result[0] if len(result) == 1 else None


def learn(samples, join_gap=0, learn_spacing=True, prune_bad=True):
    """samples: [(line image, text OCR read on it)]. Returns the shape -> text library.
    learn_spacing: also learn where spaces go (otherwise read_line's default gap is used).
    prune_bad: drop shapes behind wrong read-backs. Only for exact labels: OCR labels
    contain small errors ("mes0s"), which would make correct shapes look wrong."""
    lines = []
    for sample in samples:
        line, text = sample[0], sample[1]
        partial = len(sample) > 2 and sample[2]   # text is only the start of what's on the line
        ink = ink_mask(line)
        runs = split_shapes(ink, join_gap)
        keys = [shape_key(ink, s, e) for s, e in runs]
        lines.append((keys, text.replace(" ", "").replace("I", "l"), runs, text, partial))

    # Pass 1: lines with one shape per letter label single letters (majority vote per shape),
    # and record, per letter, the gaps after it inside words and before a space.
    votes = defaultdict(Counter)
    inside, before_space = defaultdict(list), defaultdict(list)
    for keys, letters, runs, text, partial in lines:
        if partial and len(keys) > len(letters):
            keys, runs = keys[:len(letters)], runs[:len(letters)]   # label just the known start
        if len(keys) == len(letters):
            for k, ch in zip(keys, letters):
                votes[k][ch] += 1
            starts = _letter_word_starts(text)
            for j in range(1, len(runs)):
                (before_space if starts[j] else inside)[letters[j - 1]].append(runs[j][0] - runs[j - 1][1])
    singles = {k: c.most_common(1)[0][0] for k, c in votes.items()}
    # A shape much wider than other shapes of the same letter is really letters touching (e.g. "k"
    # plus a hyphen) that got the wrong label: drop it, so lines with it read as unknown.
    narrowest = {}
    for k, ch in singles.items():
        narrowest[ch] = min(narrowest.get(ch, 99), int(k.split(":")[0]))
    singles = {k: ch for k, ch in singles.items() if int(k.split(":")[0]) <= narrowest[ch] + 2}

    # Pass 2: lines with fewer shapes than letters contain touching letters; line them up
    # against the known single letters to label the multi-letter shapes.
    multi = defaultdict(Counter)
    for keys, letters, _, _, partial in lines:
        if not partial and len(keys) < len(letters):
            found = align(keys, letters, singles)
            for k, text in (found or {}).items():
                multi[k][text] += 1
    font = dict(singles)
    # A multi-letter shape seen only once may be a fluke (e.g. the cursor drawn over two letters).
    font.update({k: c.most_common(1)[0][0] for k, c in multi.items() if sum(c.values()) >= 2})
    if join_gap:
        font[JOIN_GAP_KEY] = join_gap

    # Space gaps: a common cutoff, plus a letter's own where that misjudges fewer of its gaps.
    all_inside = sorted(g for gs in inside.values() for g in gs)
    all_space = sorted(g for gs in before_space.values() for g in gs)
    if learn_spacing and all_inside and all_space:
        def best_cutoff(w, s):
            # The gap from which on it's a space, misclassifying the fewest observed gaps.
            return min(range(2, 12), key=lambda t: (sum(g >= t for g in w) + sum(g < t for g in s), t))
        common = best_cutoff(all_inside, all_space)
        font[SPACE_GAP_KEY] = common
        per_letter = {}
        for ch in set(inside) | set(before_space):
            t = best_cutoff(inside.get(ch, []), before_space.get(ch, []))
            errors = lambda cut: (sum(g >= cut for g in inside.get(ch, [])) + sum(g < cut for g in before_space.get(ch, [])))
            if errors(t) < errors(common):
                per_letter[ch] = t
        font[SPACE_AFTER_KEY] = per_letter
    return prune(font, samples) if prune_bad else font


def teach(font, samples, max_letters=8, variants=False):
    """Add the shapes a font is missing from exactly-labelled lines: [(line image, its exact text)].
    Every shape the font already knows (letters and touching pairs) must match its part of the text;
    the unknown shapes take the rest, 1..max_letters letters each. A line counts only if that lines
    up exactly one way, and a shape only if every line it's in gives it the same letters. A line
    where a letter the font already has comes out as a different shape is left out: in a pixel font
    a letter never changes, so that letter is damaged (partly covered, or a speck on it).
    variants=True keeps such lines: for another machine's rendering of known letters (the Mac's "d"), where the
    caller requires each new shape in several lines (see tools/learn_mac_font.py).
    Returns (new shapes {key: text}, problems [(text, why)]); the font itself isn't changed."""
    letters_known = {t for k, t in font.items() if not k.startswith("__") and len(t) == 1}
    votes, problems = defaultdict(set), []
    for line, text in samples:
        ink = ink_mask(line)
        runs = split_shapes(ink, font.get(JOIN_GAP_KEY, 0))
        keys = [shape_key(ink, s, e) for s, e in runs]
        letters = text.replace(" ", "").replace("I", "l")   # (the font stores capital I as l: see fix_capital_i)
        ways = []

        def solve(i, j, got):
            if len(ways) > 1:
                return
            if i == len(keys):
                if j == len(letters):
                    ways.append(dict(got))
                return
            known = font.get(keys[i])
            if known is not None:
                if letters.startswith(known, j):
                    solve(i + 1, j + len(known), got)
                return
            for k in range(1, max_letters + 1):
                if j + k <= len(letters) and got.get(keys[i], letters[j:j + k]) == letters[j:j + k]:
                    solve(i + 1, j + k, {**got, keys[i]: letters[j:j + k]})

        solve(0, 0, {})
        if len(ways) != 1:
            problems.append((text, "doesn't line up" if not ways else "lines up more than one way"))
            continue
        damaged = sorted(t for t in ways[0].values() if t in letters_known)
        if damaged and not variants:
            problems.append((text, f"letters {damaged} look different from the known ones (damaged): not used"))
            continue
        for k, t in ways[0].items():
            votes[k].add(t)
    new = {}
    for k, ts in votes.items():
        if len(ts) == 1:
            new[k] = ts.pop()
        else:
            problems.append((sorted(ts), "one shape, different letters in different lines"))
    return new, problems


def prune(font, samples, rounds=3):
    """Drop shapes that take part in more wrong read-backs of the samples than right ones, so
    lines containing them read as unknown (None) instead of confidently wrong."""
    for _ in range(rounds):
        good, bad = Counter(), Counter()
        for sample in samples:
            line, text = sample[0], sample[1]
            partial = len(sample) > 2 and sample[2]
            got = read_line(line, font)
            if got is None:
                continue
            ink = ink_mask(line)
            used = {shape_key(ink, s, e) for s, e in split_shapes(ink, font.get(JOIN_GAP_KEY, 0))}
            (good if (got.startswith(text) if partial else got == text) else bad).update(used)
        drop = [k for k in bad if bad[k] > good[k]]
        if not drop:
            break
        for k in drop:
            font.pop(k, None)
    return font


def _letter_word_starts(text):
    """For each non-space letter of text, whether a space comes right before it."""
    starts, after_space = [], False
    for c in text:
        if c == " ":
            after_space = True
        else:
            starts.append(after_space)
            after_space = False
    return starts


def capture_lines(text_x0):
    """(row, name line, price line) images from every saved capture (rows stacked 38px apart)."""
    import shop_reader as sr
    pairs = []
    for path in sorted(glob.glob(os.path.join(sr.CAPTURE_DIR, "**", "*_rows.png"), recursive=True)):
        img = cv2.imread(path)
        for k in range(img.shape[0] // sr.ROW_TEXT_H):
            row = img[k * sr.ROW_TEXT_H:(k + 1) * sr.ROW_TEXT_H]
            if not sr.is_empty_row(row):
                pairs.append((row, row[1:20, text_x0:], row[21:38, text_x0:]))
    return pairs


def save_font(font, path):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(font, f, indent=0, sort_keys=True)
    letters = "".join(sorted({c for k, t in font.items() if not k.startswith("__") for c in t}))
    print(f"Saved {len(font)} shapes to {os.path.basename(path)}: {letters}")


if __name__ == "__main__" and "--learn-tooltips" in sys.argv:
    # Tooltip title lines labelled with the item name read exactly from the shop list. Nothing adds
    # to labels.jsonl any more: the crawler's --learn-tooltips saves whole tooltips, unlabelled.
    samples = []
    with open(os.path.join(TOOLTIP_SAMPLES, "labels.jsonl"), encoding="utf-8") as f:
        for entry in map(json.loads, f):
            samples.append((cv2.imread(os.path.join(TOOLTIP_SAMPLES, entry["file"])), entry["name"],
                            entry.get("partial", False)))
    font = learn(samples, join_gap=1)
    save_font(font, TOOLTIP_FONT_PATH)
    full = [(img, name) for img, name, partial in samples if not partial]
    part = [(img, name) for img, name, partial in samples if partial]
    print(f"{sum(read_line(i, font) == n for i, n in full)} of {len(full)} full-name samples read back exactly")
    if part:
        print(f"{sum((read_line(i, font) or '').startswith(n) for i, n in part)} of {len(part)} "
              f"cut-off-name samples read back exactly (whole name, matching the known start)")

elif __name__ == "__main__" and "--learn" in sys.argv:
    import shop_reader as sr
    pairs = capture_lines(sr.TEXT_X0 - sr.ROW_X0)
    rows = [p[0] for p in pairs]
    ocr_items = sr.parse_rows_ocr(rows)
    samples = [(p[1], it["item_name"]) for p, it in zip(pairs, ocr_items)]
    samples += [(p[2], it["raw_price"]) for p, it in zip(pairs, ocr_items)]
    # Labels come from OCR (noisy), and the default word gap already works for this font.
    # Shop titles use the same font (letters item names don't have, e.g. "?", "+"): label them
    # with the more accurate OCR.
    for path in sorted(glob.glob(os.path.join(sr.CAPTURE_DIR, "**", "*_title.png"), recursive=True)):
        line = cv2.imread(path)
        big = cv2.resize(line, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC)
        res, _ = sr.ocr_small(cv2.copyMakeBorder(big, 20, 20, 20, 20, cv2.BORDER_REPLICATE))
        text = " ".join(r[1] for r in sorted(res or [], key=lambda r: r[0][0][0])).strip()
        if text:
            samples.append((line, text))
    font = learn(samples, learn_spacing=False, prune_bad=False)
    save_font(font, FONT_PATH)
