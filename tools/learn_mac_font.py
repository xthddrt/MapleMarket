"""Learn the shapes the Mac draws differently from the shop font (templates/shop_font.json, learned on Windows),
into templates/shop_font_mac.json, which shop_reader adds to the font when it reads the Mac's way (READ_AS "mac").

Without them 29% of the Mac's item-name lines didn't read exactly (2026-10-11), each costing an OCR pass and up to
three fresh screenshots: the game draws "d" with a rounder bottom there, and a few letter pairs touch that don't on
Windows ("st", "sy", "mw"). Prices all read.

How: every name line in the Mac's saved shop lists (captures/*/*/*_rows.png) that doesn't read exactly is read
with its unknown shapes as wildcards (1-4 letters each) and matched against the game's item names; a line is
labelled only when exactly one visible text fits (a name the list cut off with "..." fits on its start). Then
font_reader.teach lines the shapes up with the labels; a shape is kept only when it is in at least MIN_LINES
lines and every one of them gives it the same letters. Finally every Mac line is read back with the result and
checked: no line may read as a different name than its label.

    .venv/bin/python tools/learn_mac_font.py [--write]
"""
import glob
import os
import re
import sqlite3
import sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import cv2  # noqa: E402

import font_reader as fr  # noqa: E402
import shop_reader as sr  # noqa: E402

MAC_FONT_PATH = os.path.join(ROOT, "templates", "shop_font_mac.json")
MIN_LINES = 3


def name_lines():
    tx = sr.TEXT_X0 - sr.ROW_X0
    for path in sorted(glob.glob(os.path.join(sr.CAPTURE_DIR, "*", "*", "*_rows.png"))):
        img = cv2.imread(path)
        for k in range(img.shape[0] // sr.ROW_TEXT_H):
            row = img[k * sr.ROW_TEXT_H:(k + 1) * sr.ROW_TEXT_H]
            if not sr.is_empty_row(row):
                yield row[1:20, tx:sr.TEXT_END]


def label(guessed, names):
    """The one visible text among the game's names that the line read with '?' for unknown shapes fits, or None."""
    cut = guessed.endswith("...")
    body = guessed[:-3] if cut else guessed
    pattern = "".join("[^ ]{1,4}" if c == "?" else (" ?" if c == " " else re.escape(c)) for c in body)
    rx = re.compile(pattern + ("" if cut else "$"))
    fits = {m.group(0) for n in names for m in [rx.match(n)] if m}
    if len(fits) != 1:
        return None
    return fits.pop() + ("..." if cut else "")


def main():
    names = [n for (n,) in sqlite3.connect(sr.DB_PATH).execute("SELECT name FROM game_items")]
    font = dict(sr.FONT)
    lines = list(name_lines())
    samples, unread = [], 0
    for line in lines:
        if fr.read_line(line, font) is not None:
            continue
        unread += 1
        got = fr.read_line(line, font, guess=lambda img: "?")
        text = label(got[0], names) if got else None
        if text:
            samples.append((line, text))
    print(f"{len(lines)} name lines, {unread} don't read exactly; {len(samples)} of those labelled by a unique game name")
    new, problems = fr.teach(font, samples, variants=True)
    # Lines that back a new shape: those that read back exactly as their label with the new shapes (a line teach
    # couldn't line up doesn't count).
    with_new, uses = {**font, **new}, Counter()
    for line, text in samples:
        if fr.read_line(line, with_new) == text:
            ink = fr.ink_mask(line)
            uses.update({fr.shape_key(ink, s, e) for s, e in fr.split_shapes(ink, font.get(fr.JOIN_GAP_KEY, 0))})
    keep = {k: t for k, t in new.items() if uses[k] >= MIN_LINES}
    print(f"teach: {len(new)} new shapes, {len(keep)} in >= {MIN_LINES} lines: "
          + ", ".join(f"{t!r} x{uses[k]}" for k, t in sorted(keep.items(), key=lambda kt: -uses[kt[0]])))
    for p in Counter(why for _, why in problems).most_common():
        print(f"  not used: {p[1]} lines: {p[0]}")

    merged = {**font, **keep}
    wrong, now_read = [], 0
    for line, text in samples:
        got = fr.read_line(line, merged)
        if got is not None:
            now_read += 1
            if got != text:
                wrong.append((got, text))
    still = sum(fr.read_line(line, merged) is None for line in lines)
    print(f"read back: {now_read} of {len(samples)} labelled lines now read, {len(wrong)} differently from the label; "
          f"{still} of {len(lines)} name lines still don't read exactly (were {unread})")
    for got, text in wrong[:10]:
        print(f"  WRONG: {got!r} (label {text!r})")
    if "--write" in sys.argv[1:]:
        if wrong:
            raise SystemExit("not written: some lines read differently from their labels")
        old = fr.load_font(MAC_FONT_PATH)
        fr.save_font({**old, **keep}, MAC_FONT_PATH)


if __name__ == "__main__":
    main()
