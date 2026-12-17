"""The channel queue (central_server.claim_channel; owner, 2026-12-05: "i want it simple and correct and addresses the
main edge cases"): the channels stand in one line by when each was last taken by a PC that then scraped it; a PC asking
gets the first in line no other PC is in; a channel refused or abandoned keeps its place; and the runner walks the
line by itself when the server is silent (room_mover.walk_line). Temp folder, no game, no network.

    python tests/test_channel_queue.py      ends with FAILURES: n
"""
import os
import sys
import tempfile

TMP = tempfile.mkdtemp()
os.environ["MARKET_ROOT"] = TMP
os.environ["MARKET_DB"] = os.path.join(TMP, "central.db")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import central_server as cs  # noqa: E402
import room_mover as rm  # noqa: E402

cs.DB = cs.open_db()
checks = []
ALL = [1, 2, 3, 4, 5, 6]


def ask(m, scraped="-", cands=ALL):
    """A PC's ask: scraped "-" = a runner from before the queue (it doesn't say)."""
    body = {"machine": m, "candidates": list(cands)}
    if scraped != "-":
        body["scraped"] = scraped
    return cs.claim_channel(body)


def age(m, s):
    """The PC's claim made s seconds ago."""
    cs.ops().execute("UPDATE channel_claims SET claimed_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now', ?), "
                     "first_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now', ?) WHERE machine = ?", (f"-{s} seconds",) * 2 + (m,))
    cs.ops().commit()


def line():
    return [c for c, _ in cs.ops().execute("SELECT channel, taken_at FROM channel_line ORDER BY taken_at, channel")]


# rule 2: the first in line no other PC is in (no channel taken yet: the candidates' own order)
checks.append(("three PCs, no channel taken yet: the first three candidates, one each",
               [ask(m, None)["channel"] for m in ("a", "b", "c")], [1, 2, 3]))
# rule 4: scraped, a channel goes to the back of the line, at the time it was taken
age("a", 110), age("b", 100), age("c", 90)   # (each in its channel, the claims young: CLAIM_FIRST_S)
checks.append(("a scraped 1 and asks: 4 (never taken, ahead of the taken ones)", ask("a", 1)["channel"], 4))
checks.append(("b scraped 2: 5; c scraped 3: 6", (ask("b", 2)["channel"], ask("c", 3)["channel"]), (5, 6)))
checks.append(("the line: 1, 2, 3 by when they were taken", line(), [1, 2, 3]))
age("a", 90), age("b", 80), age("c", 70)
r = ask("a", 4)
checks.append(("a scraped 4: 1 again, the one taken longest ago, not its own 4 nor b's 5 and c's 6", r["channel"], 1))
checks.append(("...the answer's line: 2, 3, 4 (free, oldest first), then 5 and 6 (b's and c's, by when they took them), "
               "then 1 (handed out); 3 PCs scraping", (r["line"], r["n"], r["taken"]), ([2, 3, 4, 5, 6, 1], 3, [5, 6])))
# rule 5 / 4: a channel that refused entry keeps its place; the PC trying it holds it meanwhile
checks.append(("while a tries 1, b (scraped 5) gets the next in line, 2", ask("b", 5)["channel"], 2))
checks.append(("a gives up on 1 (not scraped; 1 left out of its ask): 3", ask("a", None, [2, 3, 4, 5, 6])["channel"], 3))
checks.append(("...and 1 kept its place: c (scraped 6) gets it", ask("c", 6)["channel"], 1))
# rule 3: a PC that stops mid-channel: its channel is its own CLAIM_IDLE_S, then first in line again
age("b", cs.CLAIM_IDLE_S + 60)
age("a", 100)
checks.append(("b stopped in 2, 9 min ago, no crawl there: a (scraped 3) gets 2, never told scraped",
               ask("a", 3)["channel"], 2))
# a runner stopped right after its claim, before its first crawl there: CLAIM_FIRST_S, not CLAIM_IDLE_S (owner, 2026-12-17:
# "ok make it a 2min hold yes")
age("a", cs.CLAIM_FIRST_S - 30)
checks.append(("a claimed 2 90 s ago, no crawl yet: still a's", ask("c", None, [2])["channel"], None))
age("a", cs.CLAIM_FIRST_S + 30)
checks.append(("...150 s ago, still no crawl there: free again (not after 8 min)", ask("c", None, [2])["channel"], 2))
# a PC handed the same channel twice in a row: the second pass's stamp is its second hand-out, not its first claim
# (mini-8-6, 2026-12-05: its stamp stayed at its first claim, channel 16 always the oldest, handed back for 43 min)
cs.ops().execute("DELETE FROM channel_claims"); cs.ops().execute("DELETE FROM channel_line"); cs.ops().commit()
ask("x", None, [1])
age("x", 600)                          # (first claimed 10 min ago)
ask("x", 1, [1])                       # (scraped 1, handed 1 again: the only candidate)
cs.ops().execute("UPDATE channel_claims SET claimed_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-120 seconds') "
                 "WHERE machine = 'x'"); cs.ops().commit()   # (handed 1 again 2 min ago; first_at stays 10 min ago)
ask("x", 1)                            # (scraped 1 again)
stamp = cs.ops().execute("SELECT round((julianday('now') - julianday(taken_at)) * 1440) FROM channel_line "
                         "WHERE channel = 1").fetchone()[0]
checks.append(("handed the same channel twice: its stamp is the second hand-out (2 min ago), not the first (10 min)",
               stamp, 2.0))
checks.append(("...so the next ask gets a channel not yet taken, not 1 again", ask("x", None)["channel"] != 1, True))
# a runner from before the queue doesn't say what it scraped: in it LEFT_MIN_S or more, it did
cs.ops().execute("DELETE FROM channel_claims"); cs.ops().execute("DELETE FROM channel_line"); cs.ops().commit()
ask("old", cands=[1, 2])
age("old", 30)
ask("old", cands=[2, 1])
checks.append(("an old runner 30 s in 1 (refused), then asking again: 1 not counted as scraped", line(), []))
age("old", 120)
ask("old", cands=[1, 2])
checks.append(("...120 s in 2, then asking again: 2 scraped, to the back of the line", line(), [2]))
# a channel scraped with no claim of it here (the server was silent): to the back of the line, now
ask("new", 6, cands=[1, 2, 3])
checks.append(("a channel scraped while the server was silent (no claim of it): in the line all the same",
               6 in line(), True))
checks.append(("every candidate another PC's: None", ask("third", None, [1, 3])["channel"], None))
try:
    cs.claim_channel({"machine": "", "candidates": [1]}); refused = False
except ValueError:
    refused = True
checks.append(("an ask without its machine is refused", refused, True))

# the runner, the server silent: the line of its last answer walked alone
rm.LINE[0] = (list(range(1, 41)), 13)
picks = [rm.walk_line(range(1, 41)) for _ in range(40)]
checks.append(("walk_line, 13 PCs: the 13th in line (each other PC took one), then every 13th on", picks[:4], [13, 26, 39, 12]))
checks.append(("...every channel within 40 picks: a PC that stops leaves none unvisited", sorted(picks), list(range(1, 41))))
rm.LINE[0] = (list(range(1, 41)), 20)
picks = [rm.walk_line(range(1, 41)) for _ in range(40)]
checks.append(("...20 PCs (a factor of 40): the step is 21, still every channel", (picks[0], sorted(picks) == list(range(1, 41))),
               (21, True)))
rm.LINE[0] = ([5, 6, 7], 2)
checks.append(("...a channel not among the candidates (refused this round) is passed over",
               [rm.walk_line([5, 7]) for _ in range(3)], [5, 7, 5]))
rm.LINE[0] = ([9], 13)
checks.append(("...a line of one channel", rm.walk_line([9]), 9))
rm.LINE[0] = None
checks.append(("...no line yet (just started): one of the candidates", rm.walk_line([3, 4]) in (3, 4), True))
rm.LINE[0] = None

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f": got {got!r}, want {want!r}")
print("FAILURES:", bad)
