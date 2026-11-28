"""A new character from character select to the Free Market, in one go (owner, 2026-11-27 21:1x: "consolidate the entire
flow. from character creation to in fm"). Each stage is its own tool, run in turn; any stage that stops, stops it all
(nothing more pressed), and --from starts again at a stage:

  create  new-acc-to-fm/create_character.py NAME   12/5/4/4, the name, OK (at character select)
  setup   new-acc-to-fm/setup_character.py --slot N  log in, the owner's first-login set-up (Shift jump, C attack, ...)
  route   new-acc-to-fm/replay_route.py           the tutorial maps 0 -> 40 by the owner's keys
  fm      new-acc-to-fm/maple_island.py to-fm     snails to 150 mesos (level-ups: AP to HP), the ship, the owner's ledges to
                                          each portal, the death on 10001020, the town, the FM's door

    DISPLAY=:9 MM_NESTED=1 python new-acc-to-fm/new_to_fm.py NAME [--slot 1] [--from setup]

Run it in its own scope: systemd-run --user --scope -p MemoryMax=2G ... (the owner types any password or code).
"""
import argparse
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STAGES = ["create", "setup", "route", "fm"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("name", help="the new character's name (12 letters or digits at most)")
    ap.add_argument("--slot", type=int, default=1, help="its place at character select (1 on a new account)")
    ap.add_argument("--from", dest="start", default="create", choices=STAGES)
    a = ap.parse_args()
    py, tools = sys.executable, os.path.dirname(os.path.abspath(__file__))
    cmds = {"create": [py, "-W", "ignore", os.path.join(tools, "create_character.py"), a.name],
            "setup": [py, "-W", "ignore", os.path.join(tools, "setup_character.py"), "--slot", str(a.slot)],
            "route": [py, "-W", "ignore", os.path.join(tools, "replay_route.py")],
            "fm": [py, "-W", "ignore", os.path.join(tools, "maple_island.py"), "to-fm"]}
    t_all = time.time()
    for stage in STAGES[STAGES.index(a.start):]:
        t0 = time.time()
        print(time.strftime("%H:%M:%S"), f"== {stage}", flush=True)
        code = subprocess.call(cmds[stage], cwd=ROOT)
        print(time.strftime("%H:%M:%S"), f"== {stage}: {'done' if code == 0 else f'STOPPED (exit {code})'} in "
              f"{time.time() - t0:.0f} s", flush=True)
        if code != 0:
            sys.exit(f"stopped at {stage}; again from there: --from {stage}")
    print(time.strftime("%H:%M:%S"), f"IN THE FREE MARKET: {a.name}, {(time.time() - t_all) / 60:.1f} min", flush=True)


if __name__ == "__main__":
    main()
