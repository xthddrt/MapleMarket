"""A channel another PC just left is taken for LEFT_S, so a second PC doesn't scrape it again while its crawls aren't in
the coverage yet (2026-11-25 12:05-12:17 CST: uploads held up, channels 39, 30 and 6 each scraped twice). A channel held
under LEFT_MIN_S (refused, never scraped) isn't.

    python tests/test_channel_left.py      ends with FAILURES: n
"""
import os
import sys
import tempfile

TMP = tempfile.mkdtemp()
os.environ["MARKET_ROOT"] = TMP
os.environ["MARKET_DB"] = os.path.join(TMP, "central.db")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import central_server as cs  # noqa: E402

cs.DB = cs.open_db()
checks = []
claim = lambda m, *c: cs.claim_channel({"machine": m, "candidates": list(c)})["channel"]
age = lambda m, s: (cs.ops().execute("UPDATE channel_claims SET claimed_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now', ?) "
                                     "WHERE machine = ?", (f"-{s} seconds", m)), cs.ops().commit())

checks.append(("linux3 claims 39", claim("linux3", 39, 30), 39))
age("linux3", 400)                    # (scraped it for ~7 min)
checks.append(("... then 30: 39 is left", claim("linux3", 30, 18), 30))
checks.append(("another PC: 39 (just left by linux3) and 30 (held) are taken", claim("pc6", 39, 30, 6), 6))
checks.append(("... linux3 itself may come back to 39", claim("linux3", 39), 39))
claim("pc6", 7)                       # (pc6 left 6 after under LEFT_MIN_S: refused, never scraped)
checks.append(("a channel held under LEFT_MIN_S isn't taken", claim("linux3", 6), 6))
cs.ops().execute("UPDATE channel_left SET left_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now', ?)", (f"-{cs.LEFT_S + 60} seconds",))
cs.ops().commit()
checks.append(("left over LEFT_S ago: free again", claim("pc6", 39, 7), 39))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f": got {got!r}, want {want!r}")
print("FAILURES:", bad)
