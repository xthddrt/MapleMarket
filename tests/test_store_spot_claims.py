"""Our accounts never set up their stores in the same channel and room at once (owner, 2026-12-10: "when there is
multiple accounts who are sellers especially all race for a buy order they all end up going to the same spot to try to
open shop all together. you need to make it aware and not overlap"): the server's spot claims (central_server.
claim_spot, POST /api/traders/spot) and the runner's side (store.claim_room, release_room, and the three places a store
search picks a room: try_here, try_last_spot, open_somewhere's loop). A server on 127.0.0.1, a temp folder, no game.
Prints each check and ends with "FAILURES: n".

    python tests/test_store_spot_claims.py
"""
import json
import os
import sys
import tempfile
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
TMP = tempfile.mkdtemp(prefix="mm_spot_claims_")
os.environ["MARKET_ROOT"] = TMP
os.environ["MARKET_DB"] = os.path.join(TMP, "central.db")
os.environ.pop("REVIEW_PASSWORD", None)
import central_server as cs  # noqa: E402
from http.server import ThreadingHTTPServer  # noqa: E402

checks = []
B, C, I = "Brahma", "Counterfeits", "Illusionists"

# --- the server's claims
cs._SPOT_CLAIMS.clear()
T = 1_000_000.0
checks.append(("a free room: claimed", cs.claim_spot({"account": B, "channel": 30, "room": 4}, now=T), {"ok": True}))
checks.append(("another account in the same channel and room: refused, with who and when",
               cs.claim_spot({"account": I, "channel": 30, "room": 4}, now=T + 7), {"ok": False, "by": B, "age_s": 7.0}))
checks.append(("... the same room in another channel is free", cs.claim_spot({"account": I, "channel": 31, "room": 4}, now=T + 8),
               {"ok": True}))
checks.append(("... and its own claim again is never refused",
               cs.claim_spot({"account": B, "channel": 30, "room": 4}, now=T + 9)["ok"], True))
checks.append(("a claim SPOT_CLAIM_S old is gone: the room is free again",
               cs.claim_spot({"account": C, "channel": 30, "room": 4}, now=T + 9 + cs.SPOT_CLAIM_S)["ok"], True))
cs.claim_spot({"account": B, "channel": 16, "room": 5}, now=T + 200)
checks.append(("one claim an account: its new one replaces its last",
               (cs.claim_spot({"account": I, "channel": 16, "room": 5}, now=T + 201)["ok"],
                cs._SPOT_CLAIMS[B][:2]), (False, (16, 5))))
cs.claim_spot({"account": B, "channel": None, "room": None}, now=T + 202)
checks.append(("a dropped claim (room null): the room free at once",
               (B in cs._SPOT_CLAIMS, cs.claim_spot({"account": I, "channel": 16, "room": 5}, now=T + 203)["ok"]),
               (False, True)))
try:
    cs.claim_spot({"channel": 1, "room": 1})
    checks.append(("no account: refused as a bad request", "taken", "ValueError"))
except ValueError:
    checks.append(("no account: refused as a bad request", "ValueError", "ValueError"))

# --- over HTTP, as the runners call it
cs._SPOT_CLAIMS.clear()
cs.TOKEN = "t0ken"
srv = ThreadingHTTPServer(("127.0.0.1", 0), cs.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
CFG = {"server": f"http://127.0.0.1:{srv.server_address[1]}", "token": "t0ken"}

import store  # noqa: E402
import sync_client  # noqa: E402
import traders  # noqa: E402
import room_mover as rm  # noqa: E402
import channel as chan  # noqa: E402

saved = {"load_config": sync_client.load_config, "account": traders.account}
me = [I]
sync_client.load_config = lambda *a, **k: CFG
traders.account = lambda: me[0]
logs = []
log = logs.append

try:
    sync_client.post({"server": CFG["server"], "token": "wrong"}, "/api/traders/spot", {"account": B, "channel": 1, "room": 1})
    checks.append(("POST /api/traders/spot needs the token", "taken", "401"))
except Exception as e:   # noqa: BLE001
    checks.append(("POST /api/traders/spot needs the token", "401" in str(e), True))
me[0] = B
checks.append(("claim_room: Brahma takes channel 30 room 4", store.claim_room(30, 4, log), True))
me[0] = I
checks.append(("... Illusionists is told no, and why", (store.claim_room(30, 4, log), "Brahma is setting up its store there" in logs[-1]),
               (False, True)))
checks.append(("... another room is Illusionists'", store.claim_room(16, 5, log), True))
store.release_room(log)
me[0] = C
checks.append(("release_room: Illusionists' claim dropped, Counterfeits may take its room", store.claim_room(16, 5, log), True))
me[0] = None
checks.append(("no trader account (a scraper): never asks, always tried", store.claim_room(30, 4, log), True))
me[0] = I
sync_client.load_config = lambda *a, **k: {"server": "http://127.0.0.1:9", "token": "t0ken"}
checks.append(("the server out of reach: tried anyway, logged", (store.claim_room(30, 4, log), "tried anyway" in logs[-1]),
               (True, True)))
sync_client.load_config = lambda *a, **k: CFG
store.SPOT_CLAIMS = False
checks.append(("off (SPOT_CLAIMS False): as before", store.claim_room(30, 4, log), True))
store.SPOT_CLAIMS = True

# --- where a store search picks a room
cs._SPOT_CLAIMS.clear()
cs.claim_spot({"account": B, "channel": 13, "room": 15})   # (Brahma, first after the race, tries the room they all stand in)
saved_rm = (rm.where_am_i, rm.back_to_entrance, rm.enter_room, rm.change_channel_persistently, rm.back_to_room_entrance,
            rm.leave_room)
saved_store = {k: getattr(store, k) for k in ("measure_here", "LAST_SPOT", "crawl_db", "learn_rule", "spot_tries",
                                              "cached_space_chances", "roomy_places", "try_here", "try_last_spot",
                                              "entrance_position", "next_place", "open_at_free_spot",
                                              "set_store_location", "travel_s", "SEARCH_ROOMS")}
saved_chan = dict(chan.STATE)
try:
    rm.where_am_i = lambda hwnd, fresh=False, log=print: 15

    def no_look(*a, **k):
        raise AssertionError("looked for a spot in a room another account claimed")
    store.measure_here = no_look
    checks.append(("try_here: the room we all stand in after a race, claimed by Brahma: Illusionists doesn't try it",
                   store.try_here(None, 13, log), ("skip", 15)))

    last = os.path.join(TMP, "store_last_spot.json")
    json.dump({"channel": 13, "room": 15, "at": time.time(), "sign_y": 400, "dot": [90.0, 50.0], "door": True},
              open(last, "w"))
    store.LAST_SPOT = last
    checks.append(("try_last_spot: our last spot's room claimed by Brahma: not gone back to",
                   store.try_last_spot(None, 13, log), ("skip", 13, None)))
    # the owner's rooms kept out (store_skip_rooms; owner, 2026-12-18: "stop choosing that room. go to another channel")
    cs._SPOT_CLAIMS.clear()
    sync_client.load_config = lambda *a, **k: dict(CFG, store_skip_rooms=[[13, 15]])
    checks.append(("try_last_spot: our last spot's room kept out by store_skip_rooms: not gone back to",
                   (store.try_last_spot(None, 13, log), "kept out (store_skip_rooms)" in logs[-1]),
                   (("skip", 13, None), True)))
    sync_client.load_config = lambda *a, **k: CFG

    # open_somewhere: Brahma claimed channel 30 room 4 (the door spot all three would pick); Illusionists goes on to
    # the next place, channel 16 room 5
    cs._SPOT_CLAIMS.clear()
    cs.claim_spot({"account": B, "channel": 30, "room": 4})
    went = []
    store.crawl_db = lambda central=False: None
    store.learn_rule = lambda log: 0
    store.spot_tries = lambda: []
    store.cached_space_chances = lambda: (None, None)
    store.roomy_places = lambda *a, **k: [(30, 4), (16, 5)]
    store.try_here = lambda hwnd, ch, log=print: ("skip", None)
    store.try_last_spot = lambda hwnd, ch, log=print: ("skip", ch, None)
    store.entrance_position = lambda hwnd: (600.0, 3.0)
    store.travel_s = lambda a, b: 1.0
    store.next_place = lambda at, ch, left, *a, **k: sorted(left)[0]
    here = ["entrance"]
    rm.where_am_i = lambda hwnd, fresh=False, log=print: here[0]
    rm.back_to_entrance = lambda hwnd, log=print: True

    def change(hwnd, ch, log=print, **k):
        went.append(("channel", ch))
        chan.STATE["channel"] = ch
        return True
    rm.change_channel_persistently = change

    def enter(hwnd, room, log=print, **k):
        went.append(("room", room))
        return True
    rm.enter_room = enter
    store.open_at_free_spot = lambda hwnd, room, db, log=print, door_only=False: "named"
    store.set_store_location = lambda *a, **k: None
    chan.STATE["channel"] = 13
    up = store.open_somewhere(None, log)
    checks.append(("open_somewhere: channel 30 room 4 claimed by Brahma is skipped, the store goes up in channel 16 "
                   "room 5", (up, list(went)), (True, [("channel", 16), ("room", 5)])))
    checks.append(("... and that room is Illusionists' claim now", cs._SPOT_CLAIMS.get(I, (None, None))[:2], (16, 5)))
    # store_skip_rooms: nobody claimed channel 30 room 4, the owner's list keeps the search out of it
    cs._SPOT_CLAIMS.clear()
    went.clear()
    chan.STATE["channel"] = 13
    sync_client.load_config = lambda *a, **k: dict(CFG, store_skip_rooms=[[30, 4]])
    up = store.open_somewhere(None, log)
    checks.append(("store_skip_rooms [[30, 4]]: that room skipped, the store goes up in channel 16 room 5",
                   (up, list(went)), (True, [("channel", 16), ("room", 5)])))
    checks.append(("... and the log says so", "  kept out of (store_skip_rooms): ch 30 room 4" in logs, True))
    sync_client.load_config = lambda *a, **k: CFG
    went.clear()
    up = store.open_somewhere(None, log)
    checks.append(("... none listed: channel 30 room 4 tried first again", (up, list(went)), (True, [("channel", 30), ("room", 4)])))
    store.open_at_free_spot = lambda hwnd, room, db, log=print, door_only=False: "nothing"
    rm.back_to_room_entrance = lambda hwnd, room, log=print, **k: True
    rm.leave_room = lambda hwnd, log=print, **k: True
    store.SEARCH_ROOMS = 1   # (one room looked into, no spot: the search over)
    cs._SPOT_CLAIMS.clear()
    went.clear()
    chan.STATE["channel"] = 13
    up = store.open_somewhere(None, log)
    checks.append(("a search that ends without a store drops its claim", (up, I in cs._SPOT_CLAIMS), (False, False)))
finally:
    (rm.where_am_i, rm.back_to_entrance, rm.enter_room, rm.change_channel_persistently, rm.back_to_room_entrance,
     rm.leave_room) = saved_rm
    for k, v in saved_store.items():
        setattr(store, k, v)
    chan.STATE.clear()
    chan.STATE.update(saved_chan)
    sync_client.load_config, traders.account = saved["load_config"], saved["account"]
    srv.shutdown()

src = open(os.path.join(ROOT, "deploy", "push_server.py")).read()
checks.append(("deploy/push_server.py sends central_server.py", "central_server.py" in src, True))

bad = 0
for name, got, want in checks:
    good = got == want
    bad += not good
    print(f"{'ok  ' if good else 'FAIL'} {name}" + ("" if good else f"\n       got  {got}\n       want {want}"))
print(f"FAILURES: {bad}")
sys.exit(1 if bad else 0)
