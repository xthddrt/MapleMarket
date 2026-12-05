"""room_mover.enter_stalest: after each channel, the channel the server hands us is entered; one that refuses entry is
tried CHANNEL_TRIES times, then the next in the server's line is asked for (the channel queue, owner 2026-12-05; before
it the stalest 8 times, the 2nd twice, the rest once); a server refusal isn't a stuck client. Offline: the game and the
server are faked.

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
N = rm.CHANNEL_TRIES
wait, rm.NONE_FREE_WAIT_S = rm.NONE_FREE_WAIT_S, 0
try:
    rm.to_entrance = lambda hwnd: True
    asked = []
    rm.claim_channel = lambda order, **kw: asked.append((order[:], kw.get("scraped"))) or (order[0], None)
    fake_game({3})
    checks.append(("1 and 4 full: each tried CHANNEL_TRIES times, then the next in line asked for, 3 lets us in",
                   (rm.enter_stalest(None, [1, 4, 3, 16], log=quiet, scraped=9), tried[:]), ((3, False, 0), [1] * N + [4] * N + [3])))
    checks.append(("...each ask leaves out the channels that refused; the channel scraped is told once, with the first",
                   asked[:], [([1, 4, 3, 16], 9), ([4, 3, 16], None), ([3, 16], None)]))
    tried.clear()
    fake_game({1})
    checks.append(("the server's channel lets us in at once: no other tried",
                   (rm.enter_stalest(None, [1, 4, 3], log=quiet)[0], tried[:]), (1, [1])))
    tried.clear()
    fake_game(set())
    checks.append(("every channel refusing: each tried in its turn, then none",
                   (rm.enter_stalest(None, [1, 4], log=quiet)[:2], tried[:]), ((None, False), [1] * N + [4] * N)))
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
    checks.append(("1 is another PC's: the server hands out 4, entered",
                   (rm.enter_stalest(None, [1, 4, 3], log=quiet)[0], tried[:]), (4, [4])))
    tried.clear()
    fake_game({3})
    rm.claim_channel = lambda order, **kw: (None, "URLError: down")
    # (unclaimed: the line of the server's last answer walked alone, walk_line; its own checks: test_channel_queue)
    late, rm.late_claim = rm.late_claim, lambda ch, log=print, scraped=None: None
    rm.LINE[0] = ([1, 4, 3], 1)
    checks.append(("the server down: the last line walked, each channel tried in its turn",
                   (rm.enter_stalest(None, [1, 4, 3], log=quiet)[0], tried[:]), (3, [1] * N + [4] * N + [3])))
    rm.late_claim, rm.LINE[0] = late, None
    tried.clear()
    rm.claim_channel = lambda order, **kw: (None, "every channel is taken by another PC ([1, 4, 3])")
    checks.append(("every channel taken: none tried", (rm.enter_stalest(None, [1, 4, 3], log=quiet)[0], tried[:]),
                   (None, [])))
    tried.clear()
    fake_game({4})
    asked = []
    rm.claim_channel = lambda order, **kw: asked.append(order[:]) or (order[0], None)
    checks.append(("a claim made in the background (first_claim): not asked again, its channel entered",
                   (rm.enter_stalest(None, [1, 4, 3], log=quiet, first_claim=(4, None))[0], tried[:], asked),
                   (4, [4], [])))
finally:
    channel.change_channel, rm.to_entrance, rm.claim_channel, rm._vpn_dead_now = saved
    channel.LAST_UNANSWERED = False
    rm.NONE_FREE_WAIT_S = wait

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)
