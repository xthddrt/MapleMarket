"""The next channel's background claim (room_mover._pick_next), and no room memory: a room crawled moments ago, by this
PC or another, isn't left out when a channel starts (owner, 2026-12-13, OWNER_DECISIONS 202). Offline: the server's claim
stubbed."""
import os
import sys
from conclude import conclude

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import room_mover as rm  # noqa: E402

checks = []


def check(name, got, want):
    checks.append((name, got, want))


# The next channel's claim, made in the background as the last room starts (_pick_next): the channels left this pass,
# and the channel being scraped told to the server
claimed = []
saved_claim, rm.claim_channel = rm.claim_channel, lambda order, **kw: (claimed.append((list(order), kw)) or (order[0], None))
check("the background claim: the channels not refused this pass, the channel scraped told",
      (rm._pick_next([5, 6, 7, 8], {6}, 5), claimed), ((5, None), [([5, 7, 8], {"scraped": 5})]))
check("...no channel left: nothing asked", (rm._pick_next([5, 6], {5, 6}, 5), len(claimed)), (None, 1))
rm.claim_channel = saved_claim

check("no room memory: nothing in room_mover leaves out a room crawled moments ago",
      [n for n in ("recently_crawled", "ROOM_FRESH_MIN") if hasattr(rm, n)], [])

conclude(checks)
