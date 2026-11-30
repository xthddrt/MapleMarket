"""Keep what new_to_fm needs from the owner's recordings in git, new-acc-to-fm/data/ref, so a PC without captures/level15
(~7.5 GB, not in git) runs it too (owner, 2026-11-29: "can you see if new-to-fm code can run without the recordings? all
the logic should be there already"; linux-B had the code but not the recordings). Run once where the recordings are,
then commit new-acc-to-fm/data/ref:

    .venv/bin/python new-acc-to-fm/export_refs.py

  data/ref/create/<screen>.png, frames.json   create_character: the owner's screens at REF_AT (grey, the display's size),
                                              and taken.png (the "name taken" box) when this PC has it
  data/ref/setup/NN.png, steps.json           setup_character: the owner's screen 0.35 s before each press of STEPS and
                                              the owner's cursor then, by the step's name and time
  data/ref/route.json                         replay_route: read_route of the newest seg2c-route recording

Each script reads these first and the recording only when they're missing or older than its own steps (STEPS, REF_AT
changed: export again). Then checks: what was written reads back the same as from the recording.
"""
import glob
import json
import os
import shutil
import sys

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import create_character as cc   # noqa: E402
import replay_route as rr       # noqa: E402
import setup_character as sc    # noqa: E402


def main():
    # create_character
    frames = cc.refs(recording=True)
    os.makedirs(cc.REF_SAVED, exist_ok=True)
    for k, g in frames.items():
        cv2.imwrite(os.path.join(cc.REF_SAVED, f"{k}.png"), g)
    with open(os.path.join(cc.REF_SAVED, "frames.json"), "w") as f:
        json.dump(cc.REF_AT, f, indent=1)
    old_taken = os.path.join(cc.ROOT, "new-to-fm", "data", "ref", "create", "taken.png")
    if os.path.exists(old_taken):
        shutil.copy(old_taken, os.path.join(cc.REF_SAVED, "taken.png"))
    back = cc.refs()
    assert all(np.array_equal(back[k], frames[k]) for k in frames), "create frames don't read back"
    # setup_character
    steps = sc.ref_frames(recording=True)
    os.makedirs(sc.REF_SAVED, exist_ok=True)
    kept = []
    for i, st in enumerate(sc.STEPS):
        name = f"{i:02d}.png"
        cv2.imwrite(os.path.join(sc.REF_SAVED, name), steps[i][0])
        kept.append({"what": st[0], "at": st[2], "cursor": list(steps[i][1]), "file": name})
    with open(os.path.join(sc.REF_SAVED, "steps.json"), "w") as f:
        json.dump(kept, f, indent=1)
    back = sc.ref_frames()
    assert all(np.array_equal(back[i][0], steps[i][0]) and tuple(back[i][1]) == tuple(steps[i][1]) for i in steps), \
        "setup frames don't read back"
    # replay_route
    rec = sorted(glob.glob(os.path.join(rr.ROOT, "captures", "level15", "seg2c-route-*")))[-1]
    route = rr.read_route(rec)
    with open(rr.ROUTE_SAVED, "w") as f:
        json.dump(route, f)
    assert json.loads(json.dumps(rr.saved_route())) == json.loads(json.dumps(route)), "the route doesn't read back"
    size = sum(os.path.getsize(p) for p in glob.glob(os.path.join(HERE, "data", "ref", "**", "*"), recursive=True)
               if os.path.isfile(p))
    print(f"data/ref: {len(frames)} create screens{' + taken.png' if os.path.exists(old_taken) else ''}, "
          f"{len(kept)} setup steps, the route of {len(route)} maps from {os.path.basename(rec)}; {size / 1e6:.1f} MB")
    print("next: python new-acc-to-fm/create_character.py --selfcheck; python new-acc-to-fm/setup_character.py --selfcheck; "
          "python new-acc-to-fm/replay_route.py --show; then commit new-acc-to-fm/data/ref")


if __name__ == "__main__":
    main()
