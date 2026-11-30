# New account to the Free Market

A brand-new character from character select to the Free Market (map 80002000), automated from the owner's own
recordings (2026-11-27). The full story, every finding and every fix: [LEVEL15_RECORDING.md](LEVEL15_RECORDING.md).

```bash
DISPLAY=:9 MM_NESTED=1 systemd-run --user --scope -p MemoryMax=2G .venv/bin/python new-acc-to-fm/new_to_fm.py NAME --slot 1
```

`--from create|setup|route|fm` starts again at a stage. A character already in game, anywhere on the route (Snail
Hunting Ground I, Lith Harbor, ...): `new-acc-to-fm/maple_island.py to-fm`. The owner types any password or code.

| Stage | File | What |
|---|---|---|
| create | `create_character.py NAME` | 12 STR / 5 DEX / 4 / 4, the name, OK (screens checked against the owner's) |
| setup | `setup_character.py --slot N` | log in; first-login set-up: Shift = jump, C = attack, graphics Very Low |
| route | `replay_route.py` | the tutorial maps 0 -> 40 by the owner's own keys |
| fm | `maple_island.py to-fm` | snails to 150 mesos (AP to max HP), Shanks's ship, the owner's ledges to each portal, the planned death on 10001020, the town, the FM's door |

Also here: `terrain.py` (the map file's footholds, ladders, ropes, portals; the planner: walks, falls, drops, jumps,
climbs, rope hops), `mob_packets.py` / `stat_packets.py` (message decoders), `record_play.py` (record the owner:
screen, keys, packet offsets), `fight_review.py` / `fight_loop.py` / `upkeep.py` (measuring the owner vs the bot),
`data/` (the owner's ledges per map `owner_paths.json`, the island quests, screen templates, the three logics).
Each has `--selfcheck` or `--show` where it makes sense; `MM_TRACE=1` logs every movement step.

**Needs:** the owner's screens and route as kept in git, `data/ref/` (`export_refs.py`, run once where the owner's
recordings `captures/level15/` are: ~7.5 GB, not in git; a script falls back to those recordings when `data/ref` is
missing or older than its own steps), the display's own packet recording (client-server's
`~/client-server/captures/sandbox-<N>-*.jsonl`, or the checkout's `captures/packets/proxy-*.jsonl` from its sandbox's
packet_proxy), and the game's map file in the display's Wine prefix.
