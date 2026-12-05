"""room_mover.enter_stalest: after each channel, the stalest channel is tried 3 times, the 2nd stalest twice, every other
once, in order, until one lets us in (owner, 2026-11-15); a server refusal isn't a stuck client; a channel another PC
holds is passed over. Offline: the game and the server are faked.

    python tests/test_enter_stalest.py      ends with FAILURES: n
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import channel  # noqa: E402
import room_mover as rm  # noqa: E402

checks = []
tried = []
saved = (channel.change_channel, rm.to_entrance, rm.claim_channel, rm._vpn_dead_now)


def fake_game(lets_in, refusal=True, unanswered=False):
    """change_channel: True for channels in lets_in, else a refusal (or a non-refusal failure; unanswered: one the game
    server didn't answer at all)."""
    def change(hwnd, ch, log=print, confirm=True):
        tried.append(ch)
        channel.LAST_REFUSED = ch not in lets_in and refusal
        channel.LAST_UNANSWERED = ch not in lets_in and not refusal and unanswered
        return ch in lets_in
    channel.change_channel = change


quiet = lambda *a: None
try:
    rm.to_entrance = lambda hwnd: True
    rm.claim_channel = lambda order, **kw: (order[0], None)
    fake_game({3})
    checks.append(("1 and 4 full: 1 TRIES_BY_RANK[0] times, 4 twice, then 3 (once is enough)",
                   (rm.enter_stalest(None, [1, 4, 3, 16], log=quiet), tried[:]), ((3, False, 0), [1] * rm.TRIES_BY_RANK[0] + [4, 4, 3])))
    tried.clear()
    fake_game({16})
    checks.append(("1, 4, 3 full: the rest once each, in order",
                   (rm.enter_stalest(None, [1, 4, 3, 16], log=quiet)[0], tried[:]), (16, [1] * rm.TRIES_BY_RANK[0] + [4, 4, 3, 16])))
    tried.clear()
    fake_game({1})
    checks.append(("the stalest lets us in at once: no other tried",
                   (rm.enter_stalest(None, [1, 4, 3], log=quiet)[0], tried[:]), (1, [1])))
    tried.clear()
    fake_game(set(), refusal=False)
    checks.append(("changes failing without a refusal: stuck after STUCK_CHANNELS",
                   (rm.enter_stalest(None, [1, 4, 3, 16], log=quiet)[:2], len(tried)), ((None, True), rm.STUCK_CHANNELS)))
    # (the server didn't answer a change at all: the VPN exit looked at once; dead, the client is restarted after that
    #  one change, not STUCK_CHANNELS of them, ~20 s on a dead connection: Mini-1 :5, 2026-12-04 16:35-17:12)
    for dead, want_tries, want_looks in ((True, 1, 1), (False, rm.STUCK_CHANNELS, rm.STUCK_CHANNELS - 1)):
        tried.clear()
        looks = []
        rm._vpn_dead_now = lambda log, dead=dead: looks.append(1) or dead
        fake_game(set(), refusal=False, unanswered=True)
        checks.append((f"changes the server didn't answer, the VPN exit {'dead' if dead else 'fine'}: stuck after "
                       f"{want_tries}, the exit looked at {want_looks} times",
                       (rm.enter_stalest(None, [1, 4, 3, 16], log=quiet)[:2], len(tried), len(looks)),
                       ((None, True), want_tries, want_looks)))
    tried.clear()
    looks = []
    rm._vpn_dead_now = lambda log: looks.append(1) or True
    fake_game(set(), refusal=False)
    checks.append(("changes failing without a refusal, the server's answer not known: the exit not looked at",
                   (rm.enter_stalest(None, [1, 4, 3, 16], log=quiet)[:2], len(tried), len(looks)),
                   ((None, True), rm.STUCK_CHANNELS, 0)))
    channel.LAST_UNANSWERED = False
    tried.clear()
    fake_game({4})
    rm.claim_channel = lambda order, **kw: (4, None) if 1 in order else (order[0], None)
    checks.append(("1 is another PC's: passed over; 4 is then the stalest, tried first",
                   (rm.enter_stalest(None, [1, 4, 3], log=quiet)[0], tried[:]), (4, [4])))
    tried.clear()
    fake_game({3})
    rm.claim_channel = lambda order, **kw: (None, "URLError: down")
    # (unclaimed, the 5 stalest are shuffled first (unclaimed_order, 2026-11-24; its own checks: test_channel_claims):
    #  left as they are here, so the order of tries is known. Was flaky since the shuffle came: 5 runs in 6 failed)
    shuffle, rm.unclaimed_order = rm.unclaimed_order, list
    late, rm.late_claim = rm.late_claim, lambda ch, log=print: None
    checks.append(("the server down: tried unclaimed, same order",
                   (rm.enter_stalest(None, [1, 4, 3], log=quiet)[0], tried[:]), (3, [1] * rm.TRIES_BY_RANK[0] + [4, 4, 3])))
    rm.unclaimed_order, rm.late_claim = shuffle, late
    tried.clear()
    rm.claim_channel = lambda order, **kw: (None, "every channel is taken by another PC ([1, 4, 3])")
    checks.append(("every channel taken: none tried", (rm.enter_stalest(None, [1, 4, 3], log=quiet)[0], tried[:]),
                   (None, [])))
    tried.clear()
    fake_game({4})
    asked = []
    rm.claim_channel = lambda order, **kw: asked.append(order[:]) or (order[0], None)
    checks.append(("a claim made in the background (first_claim): not asked again; 1 another PC's, 4 tried",
                   (rm.enter_stalest(None, [1, 4, 3], log=quiet, first_claim=(4, None))[0], tried[:], asked),
                   (4, [4], [[4, 3]])))
finally:
    channel.change_channel, rm.to_entrance, rm.claim_channel, rm._vpn_dead_now = saved
    channel.LAST_UNANSWERED = False

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)
