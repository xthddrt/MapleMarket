"""The setup patrol (owner, 2026-12-07: "have all the scrapers we have save the stores that were being set up in the
database (don't store forever just say 24h max)", "just one scraper going at scraper speed goes to revisit all the
setting up shop channels/rooms"; OWNER_DECISIONS 96): every scraper's room report carries the room's shops being set
up (store.report_room_spots), the server keeps them (central_server.setup_shops) and hands one scraper, with its
channel claim, a channel with one due a look and every room of it with a shop being set up, young ones too (patrol_pick;
the PC told to patrol, its config's "setup_patrol"; owner, 2026-12-07: "choose 1 channel. then scrape all the rooms in
that channel that had a setting up shop"), and that scraper crawls only those rooms (room_mover.PATROL). Temp folder, no game, no network.
Run: python tests/test_setup_patrol.py"""
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
TMP = tempfile.mkdtemp(prefix="mm_patrol_")
os.environ["MARKET_ROOT"] = TMP
os.environ["MARKET_DB"] = os.path.join(TMP, "central.db")
os.environ.pop("REVIEW_PASSWORD", None)
import central_server as cs   # noqa: E402
import room_mover   # noqa: E402
import store   # noqa: E402
import sync_client   # noqa: E402

checks = []
cs.DB = cs.open_db()
shops = lambda: sorted(cs.ops().execute("SELECT channel, room, owner_id, shop_id FROM setup_shops"))
aged = lambda s: (cs.ops().execute("UPDATE setup_shops SET first_seen = strftime('%Y-%m-%dT%H:%M:%SZ', 'now', ?)",
                                   (f"-{s} seconds",)), cs.ops().commit())

# ---- the server's table: a room's report replaces the room's list
cs.put_room_spots({"machine": "pc1", "rooms": [{"channel": 5, "room": 7, "free": 3, "shops": 14, "setup": [[11, 101], [12, 102]]},
                                               {"channel": 5, "room": 12, "free": None, "shops": 9, "setup": [[13, 103]]},
                                               {"channel": 6, "room": 1, "free": 2, "shops": 20}]})
checks.append(("the shops being set up are kept, a room with no free-spot count too (room 12)", shops(),
               [(5, 7, 11, 101), (5, 7, 12, 102), (5, 12, 13, 103)]))
checks.append(("... and the rooms' free spots as before (not room 12's: no count)",
               [(r["channel"], r["room"]) for r in cs.room_spots()["rooms"]], [(5, 7), (6, 1)]))
aged(200)
cs.put_room_spots({"machine": "pc2", "rooms": [{"channel": 5, "room": 7, "free": 3, "shops": 14, "setup": [[12, 102], [14, 104]]}]})
checks.append(("the next visit: a shop no longer being set up leaves, a new one comes, the other rooms stay", shops(),
               [(5, 7, 12, 102), (5, 7, 14, 104), (5, 12, 13, 103)]))
age = dict(cs.ops().execute("SELECT owner_id, ROUND((julianday('now') - julianday(first_seen)) * 86400) FROM setup_shops"))
checks.append(("a shop still being set up keeps when it was first seen", (age[12] >= 199, age[14] <= 2), (True, True)))
cs.put_room_spots({"machine": "pc2", "rooms": [{"channel": 6, "room": 1, "free": 2, "shops": 20}]})
checks.append(("a report without the list (an older PC) changes nothing", len(shops()), 3))
aged(25 * 3600)
cs.put_room_spots({"machine": "pc2", "rooms": [{"channel": 9, "room": 2, "free": 1, "shops": 5, "setup": [[15, 105]]}]})
checks.append(("nothing kept past 24 hours", shops(), [(9, 2, 15, 105)]))

# ---- the pick: shops due their look (1.5 to 2.5 min after the first sighting), the channel with the most of them per
# second of the trip
checks.append(("none due: too young (under 1.5 min) or too old (over 2.5 min)",
               cs.patrol_pick([(1, 1, 60), (2, 1, 151)]), None))
checks.append(("three shops a channel change away beat one here (3 / 14.5 s vs 1 / 6.5 s)",
               cs.patrol_pick([(5, 3, 150), (9, 4, 90), (9, 4, 120), (9, 4, 150)], here=5), (9, [4])))
checks.append(("four here in two rooms beat three a channel change away (4 / 13 s vs 3 / 14.5 s); its rooms in order",
               cs.patrol_pick([(5, 8, 150), (5, 8, 150), (5, 3, 150), (5, 3, 150), (9, 4, 150), (9, 4, 150), (9, 4, 150)],
                              here=5), (5, [3, 8])))
checks.append(("a due channel brings every room of it with a shop being set up, a young one too (room 8, 20 s), not one "
               "past 2.5 min (room 1)", cs.patrol_pick([(5, 3, 150), (5, 8, 20), (5, 1, 400)]), (5, [3, 8])))
checks.append(("a channel with only young shops isn't a stop yet", cs.patrol_pick([(5, 3, 40), (5, 8, 20)]), None))
checks.append(("its young shops count for the pick: 3 shops in 2 rooms here beat 1 a channel change away",
               cs.patrol_pick([(5, 3, 100), (5, 8, 30), (5, 8, 30), (9, 4, 150)], here=5), (5, [3, 8])))

# ---- the claim: the patrol's scraper gets the channel and rooms; everyone else the line as usual
cs.ops().execute("DELETE FROM setup_shops")
cs.put_room_spots({"machine": "pc1", "rooms": [{"channel": 8, "room": 4, "free": 1, "shops": 9, "setup": [[21, 201], [22, 202]]},
                                               {"channel": 8, "room": 15, "setup": [[23, 203]]},
                                               {"channel": 3, "room": 2, "free": 1, "shops": 9, "setup": [[24, 204]]}]})
aged(120)
cs.put_room_spots({"machine": "pc1", "rooms": [{"channel": 8, "room": 4, "free": 1, "shops": 9,
                                               "setup": [[21, 201], [22, 202], [25, 205]]}]})   # (25: seen just now)
cs.PATROL_MIN_PCS = 2
claim = lambda m, patrol=True: cs.claim_channel({"machine": m, "candidates": [1, 2, 3, 8], "scraped": None, "patrol": patrol})
r = claim("pc1", patrol=False)
checks.append(("a PC not told to patrol: the line as usual", (r["channel"], r.get("rooms")), (1, None)))
r = cs.claim_channel({"machine": "old", "candidates": [1, 2, 3, 8], "scraped": None})
checks.append(("... nor one on older code (no word of it in its claim)", (r["channel"], r.get("rooms")), (2, None)))
r = claim("pc2")
checks.append(("the PC told to patrol: channel 8 (3 shops due), its two rooms",
               (r["channel"], r.get("rooms")), (8, [4, 15])))
looked = dict(cs.ops().execute("SELECT owner_id, looked_at IS NOT NULL FROM setup_shops WHERE channel = 8"))
checks.append(("every shop in its rooms has had its one look, the one seen just now in room 4 too",
               looked, {21: 1, 22: 1, 23: 1, 25: 1}))
r3 = claim("pc3")
checks.append(("a second PC told to patrol meanwhile: one patrol at a time, the line (3; 1, 2 and 8 are held)",
               (r3["channel"], r3.get("rooms")), (3, None)))
r = claim("pc2")
checks.append(("the patrol's next ask: channel 8's shops have had their look, channel 3 is another PC's: the line",
               (r["channel"], r.get("rooms")), (8, None)))
cs.ops().execute("UPDATE channel_claims SET channel = 30 WHERE machine = 'pc3'")
cs.ops().commit()
r = claim("pc2")
checks.append(("channel 3 free again: its shop due a look", (r["channel"], r.get("rooms")), (3, [2])))
line = dict(cs.ops().execute("SELECT channel, taken_at FROM channel_line"))
checks.append(("a patrol stop doesn't move its channel to the back of the line", 8 in line or 3 in line, False))
cs.PATROL_MIN_PCS = 50
aged(120)
cs.ops().execute("UPDATE setup_shops SET looked_at = NULL")
cs.ops().commit()
checks.append(("too few PCs scraping: no patrol", claim("pc2").get("rooms"), None))
cs.PATROL_MIN_PCS = 2
checks.append(("the patrol's scraper keeps it while it asks; quiet for PATROL_LEASE_S, the next one has it",
               (cs.patroller("pc9"), cs.patroller("pc9", now=cs.PATROLLER[1] + cs.PATROL_LEASE_S + 1), cs.patroller("pc2")),
               (False, True, False)))

# ---- the scraper: the list goes with its room report; a patrol claim's rooms are kept for the pass
sent = []
saved = sync_client.configured, sync_client.load_config, sync_client.post
sync_client.configured = lambda: True
conf = {"machine": "pc1", "server": "http://127.0.0.1:9", "token": "t"}
sync_client.load_config = lambda: conf
sync_client.post = lambda cfg, path, data, **kw: sent.append((path, data)) or {"channel": 8, "rooms": [15, 4], "line": [8, 1], "n": 9}
try:
    store.report_room_spots(5, 12, [], wait=True, setup=[[13, 103]])
    store.report_room_spots(5, 12, [], wait=True)
    checks.append(("room 12 (no free-spot count): sent for its shops being set up, not without them",
                   [(p, d["rooms"][0]["free"], d["rooms"][0]["setup"]) for p, d in sent], [("/api/rooms/spots", None, [[13, 103]])]))
    del sent[:]
    store.report_room_spots(5, 7, [], wait=True, setup=[])
    checks.append(("a counted room: its count, and the empty list (none being set up)",
                   (sent[0][1]["rooms"][0]["free"] > 0, sent[0][1]["rooms"][0]["setup"]), (True, [])))
    del sent[:]
    room_mover.claim_channel([1, 8])
    checks.append(('a PC without "setup_patrol" in its config doesn\'t ask for the patrol', sent[0][1]["patrol"], False))
    del sent[:]
    conf["setup_patrol"] = True
    got = room_mover.claim_channel([1, 8])
    checks.append(("with it the claim asks, and keeps the stop's channel and rooms",
                   (got, sent[0][1]["patrol"], room_mover.PATROL[0]), ((8, None), True, (8, [15, 4]))))
    sync_client.post = lambda cfg, path, data, **kw: {"channel": 1, "line": [1, 8], "n": 9}
    room_mover.claim_channel([1, 8])
    checks.append(("an answer without rooms: a whole channel as usual", room_mover.PATROL[0], None))
finally:
    sync_client.configured, sync_client.load_config, sync_client.post = saved

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f"\n       got  {got!r}\n       want {want!r}"))
print(f"FAILURES: {bad}")
sys.exit(1 if bad else 0)
