"""The runner's memory tightening (owner, 2026-12-11: "what is using all that memory [in the runner]. and what is actually
needed vs we can cut or tighten" / "Yes, build them"):

- shop_reader: every OCR reader shares one set of loaded models (same_models), each with its own detector settings,
  and reads exactly as a reader with its own models did (ocr, ocr_small, the tooltip workers on their threads);
- buyer.TextItems: the equipment table's items kept as text, parsed when looked up, read the same as the parsed table
  (equip_feed.decide), and buyer._equip_table keeps a pulled table that way;
- mem_trim: hands freed memory back (Linux), at most once every MIN_GAP_S unless forced.

    .venv/bin/python tests/test_runner_memory.py     (DISPLAY and WAYLAND_DISPLAY unset)
"""
import json
import os
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("OPENCV_FOR_THREADS_NUM", "1")
import cv2  # noqa: E402
import numpy as np  # noqa: E402
from rapidocr_onnxruntime import RapidOCR  # noqa: E402

import shop_reader as sr  # noqa: E402
import buyer  # noqa: E402
import equip_feed  # noqa: E402
import mem_trim  # noqa: E402
import sync_client  # noqa: E402

checks = []


def check(name, got, want):
    checks.append((name, got, want))


# --- one set of OCR models -------------------------------------------------------------------------------------------
big, small = sr.ocr.engine, sr.ocr_small.engine
check("ocr and ocr_small share the detector's model", big.text_det.infer is small.text_det.infer, True)
check("... and the recognizer's", big.text_rec is small.text_rec, True)
check("... each with its own detector", big.text_det is not small.text_det, True)
check("... and its own detector post-processing", big.text_det.postprocess_op is not small.text_det.postprocess_op, True)
check("ocr's detector as before: min side 736", (big.text_det.limit_type, big.text_det.limit_side_len), ("min", 736))
check("ocr_small's: max side 2000", (small.text_det.limit_type, small.text_det.limit_side_len), ("max", 2000))
check("no angle classifier loaded (never used)", sr._ENGINE.text_cls, None)

strip = np.full((40, 300, 3), 255, np.uint8)
cv2.putText(strip, "Weapon Attack +3", (5, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 0), 2)
page = np.full((700, 1000, 3), 230, np.uint8)
for i in range(8):
    cv2.putText(page, f"Shop item {i} 12,345,678 mesos", (10, 60 + 80 * i), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 0, 0), 2)


def text(res):
    return [(r[1], [[round(float(v), 1) for v in p] for p in r[0]]) for r in (res[0] or [])]


own_big = RapidOCR(use_cls=False, **sr.OCR_THREADS)
own_small = RapidOCR(use_cls=False, det_limit_type="max", det_limit_side_len=2000, **sr.OCR_THREADS)
for name, img in (("a strip", strip), ("a page", page)):
    check(f"ocr reads {name} as a reader with its own models", text(sr.ocr(img)), text(own_big(img)))
    check(f"ocr_small reads {name} as a reader with its own models", text(sr.ocr_small(img)), text(own_small(img)))
check("the page's 8 lines read", len(text(sr.ocr(page))), 8)

want = text(own_small(page)), text(own_small(strip))
got, engines = [], []


def worker():
    for _ in range(3):
        got.append((text(sr.stats_ocr(page)), text(sr.stats_ocr(strip))))
    engines.append(sr.stats_ocr.engine().engine)


ts = [threading.Thread(target=worker) for _ in range(2)]
[t.start() for t in ts]
[t.join() for t in ts]
check("two tooltip workers reading at once read as ocr_small", all(g == want for g in got) and len(got) == 6, True)
check("... each with its own reader", engines[0] is not engines[1] and engines[0] is not small, True)
check("... on the same models", all(e.text_det.infer is big.text_det.infer and e.text_rec is big.text_rec
                                    for e in engines), True)

# --- the equipment table kept as text --------------------------------------------------------------------------------
key = equip_feed.key_of({"WATK": 70}, 7)
group = {"s": [[1200000, f"Seller{i}", f"h{i}", 1796500000000 + i * 3600000] for i in range(6)], "a": [],
         "w": [[1300000, "Other", "w1"]], "ns": 4.2, "nt": 1796520000000, "q": 1250000, "nq": 3.1,
         "nqt": 1796520000000}
items = {"1332016": {key: group, equip_feed.key_of({"WATK": 67}, 7): dict(group, s=group["s"][:2])},
         "1302000": {equip_feed.key_of({"WATK": 17}, 7): dict(group, s=group["s"][:3])}}
ti = buyer.TextItems(json.loads(json.dumps(items)))
check("an item looked up reads as the parsed table", ti.get("1332016"), items["1332016"])
check("an item not in it: the default", (ti.get("1"), ti.get("1", {})), (None, {}))
check("in / len / keys / []", ("1302000" in ti, "1" in ti, len(ti), sorted(ti.keys()), ti["1302000"] == items["1302000"]),
      (True, False, 2, ["1302000", "1332016"], True))
check("looked up again: the parsed copy kept", ti.get("1332016") is ti.get("1332016"), True)
old = buyer.TextItems.KEEP
buyer.TextItems.KEEP = 1
ti2 = buyer.TextItems(items)
a = ti2.get("1332016")
ti2.get("1302000")
check("past KEEP the oldest parsed item is let go (and parsed again)", (ti2.get("1332016") is a, ti2.get("1332016") == a),
      (False, True))
buyer.TextItems.KEEP = old
check("an empty table is falsy, as an empty dict", bool(buyer.TextItems({})), False)
plain, lazy = {"meta": {"snapshot_ms": 1}, "items": items}, {"meta": {"snapshot_ms": 1}, "items": ti}
now = 1796600000000
for stats, each in (({"Weapon Attack": {"value": 70, "base": 67}, "Remaining Enhancements": {"value": 7}}, 900000),
                    ({"Weapon Attack": {"value": 70, "base": 67}, "Remaining Enhancements": {"value": 7}}, 5000000),
                    ({"Weapon Attack": {"value": 67}, "Remaining Enhancements": {"value": 7}}, 100000),
                    ({"Weapon Attack": {"value": 99}, "Remaining Enhancements": {"value": 7}}, 100000)):
    check(f"equip_feed.decide the same on the text table ({stats['Weapon Attack']['value']} WATK at {each:,})",
          equip_feed.decide(lazy, 1332016, stats, each, "Buyer", "zz", now),
          equip_feed.decide(plain, 1332016, stats, each, "Buyer", "zz", now))

real_get_new, real_configured, real_load = sync_client.get_new, sync_client.configured, sync_client.load_config
try:
    sync_client.configured, sync_client.load_config = (lambda: True), (lambda: {})
    fresh = int(time.time() * 1000)   # (a table older than buyer.MAX_AGE_MIN decides nothing)
    sync_client.get_new = lambda cfg, path, since, timeout=120: ({"meta": {"snapshot_ms": fresh}, "items": items}, "lm1")
    buyer._equip.update(table=None, pulled=0.0)
    t = buyer._equip_table()
    check("a pulled equipment table keeps its items as text", type(buyer._equip["table"]["items"]).__name__, "TextItems")
    check("... its meta as sent, its items as parsed", (buyer._equip["table"]["meta"], t["items"].get("1302000")),
          ({"snapshot_ms": fresh}, items["1302000"]))
finally:
    sync_client.get_new, sync_client.configured, sync_client.load_config = real_get_new, real_configured, real_load
    buyer._equip.update(table=None, pulled=0.0)

# --- freed memory handed back ----------------------------------------------------------------------------------------
linux = sys.platform.startswith("linux")
check("trim(force=True) runs on Linux", mem_trim.trim(force=True), linux)
check("trim() again within MIN_GAP_S: not run", mem_trim.trim(), False)
th = mem_trim.start(every_s=3600)
check("start(): a daemon thread on Linux", (th is not None and th.daemon) if linux else th is None, True)
check("start() again: the same thread (one a process)", mem_trim.start(every_s=3600) is th, True)

bad = [(n, g, w) for n, g, w in checks if g != w]
for n, g, w in checks:
    print(("ok   " if g == w else "FAIL ") + n + ("" if g == w else f"\n       got  {g!r}\n       want {w!r}"))
print(f"FAILURES: {len(bad)}")
sys.exit(1 if bad else 0)
