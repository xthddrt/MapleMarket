"""A new character's made-up name has no house style (new-to-fm/random_name.py; owner, 2026-12-30: "the new account names ...
are all the same ... two words and kettle tea, comet, idk some fern"). Every name is one the game takes (letters only, 4 to
12), names don't repeat, and no word, ending or case shape marks them as one maker's.

    python tests/test_random_name.py      ends with FAILURES: n
"""
import collections
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "new-to-fm"))
import random_name as rn  # noqa: E402

FAILURES = 0


def check(what, ok):
    global FAILURES
    print(("ok   " if ok else "FAIL ") + what)
    FAILURES += 0 if ok else 1


N = 3000
names = [rn.made_name() for _ in range(N)]
check("every name: letters only, 4 to 12 of them", all(re.fullmatch(r"[A-Za-z]{4,12}", n) for n in names))
check(f"{N} names: at least 97% different", len({n.lower() for n in names}) >= 0.97 * N)
old = "Moss Fern Willow Maple Pebble Brook Lantern Kettle Teacup Otter Finch Wren Acorn Thistle Clover Bramble Hazel " \
      "Juniper Cobble Puddle Biscuit Muffin Pickle Button Thimble Quill Comet Ember Cinder Harbor".split()
with_old = sum(any(w.lower() in n.lower() for w in old) for n in names)
check(f"the old 30 words in at most 5% of names ({with_old / N:.1%})", with_old <= 0.05 * N)
words = collections.Counter(w for n in names for w in rn.WORDS if len(w) >= 4 and w in n.lower())
top = words.most_common(1)[0] if words else ("", 0)
check(f"no word in more than 1% of names (most: {top[0]} {top[1] / N:.1%})", top[1] <= 0.01 * N)
shapes = collections.Counter("lower" if n.islower() else "upper" if n.isupper() else
                             "camel" if sum(c.isupper() for c in n) >= 2 else "title" for n in names)
check(f"several case shapes, none over 60% ({dict(shapes)})", len(shapes) >= 4 and max(shapes.values()) <= 0.6 * N)
ends = collections.Counter(n[-2:].lower() for n in names)
check(f"no two-letter ending in more than 8% of names (most: {ends.most_common(1)[0]})", ends.most_common(1)[0][1] <= 0.08 * N)
starts = collections.Counter(n[0].lower() for n in names)
check(f"names start with at least 20 different letters ({len(starts)})", len(starts) >= 20)
check("made_names(8): 8 different names", len({n.lower() for n in rn.made_names(8)}) == 8)
src = open(os.path.join(ROOT, "new-to-fm", "create_character.py")).read()
check("create_character.py makes its names with random_name, not the old word list",
      "random_name.made_names(" in src and "Lantern Kettle" not in src)
print(f"FAILURES: {FAILURES}")
sys.exit(1 if FAILURES else 0)
