"""Merge a checkout's learned portal-dot counts (templates/portal_dots_linux.json, written by its runner) onto main's, so
the checkout can pull main without losing them (owner, 2026-11-28: "push and merge everything"; a clashing local edit
of this file keeps linux/pull_main.sh from pulling, and the runner on old code). Each [seen, missed] pair: main's +
(the checkout's - the file at its own HEAD), so neither side's counts are lost.

In the checkout, with its runner's learned edit uncommitted (the runner may keep running):

    git fetch origin && python3 tools/portal_dots_merge.py          (the file now = origin/main's + this checkout's counts)
    cp templates/portal_dots_linux.json /tmp/dots.json && git checkout -- templates/portal_dots_linux.json
    git merge --ff-only origin/main && cp /tmp/dots.json templates/portal_dots_linux.json
    git commit -m "portal_dots_linux.json: portal spots <machine> learned" templates/portal_dots_linux.json && git push origin HEAD:main
"""
import json
import os
import subprocess
import sys

F = "templates/portal_dots_linux.json"


def merge(base, ours, theirs):
    """theirs + (ours - base) for every [seen, missed] pair; returns (merged, how many pairs had counts to add)."""
    added = 0
    for room, xs in ours.items():
        for x, v in xs.items():
            b = base.get(room, {}).get(x, [0, 0])
            delta = [v[0] - b[0], v[1] - b[1]]
            if delta == [0, 0]:
                continue
            t = theirs.setdefault(room, {}).setdefault(x, [0, 0])
            theirs[room][x] = [t[0] + delta[0], t[1] + delta[1]]
            added += 1
    return theirs, added


def main():
    d = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    ref = sys.argv[2] if len(sys.argv) > 2 else "origin/main"   # (linux/pull_main.sh: FETCH_HEAD)
    git = lambda *a: subprocess.run(["git", "-C", d, *a], capture_output=True, text=True, check=True).stdout   # noqa: E731
    base, theirs = json.loads(git("show", f"HEAD:{F}")), json.loads(git("show", f"{ref}:{F}"))
    with open(os.path.join(d, F), encoding="utf-8") as f:
        ours = json.load(f)
    merged, added = merge(base, ours, theirs)
    with open(os.path.join(d, F), "w", encoding="utf-8") as f:
        f.write(json.dumps(merged, indent=1))   # (the runner's own format: indent 1, no newline at the end)
    print(f"{d}: {added} pairs' counts added onto origin/main's {F}")


if __name__ == "__main__":
    b = {"1": {"10.0": [2, 1]}}
    m, n = merge(b, {"1": {"10.0": [4, 1], "20.0": [1, 0]}}, {"1": {"10.0": [3, 2]}, "2": {"5.0": [1, 1]}})
    assert n == 2 and m == {"1": {"10.0": [5, 2], "20.0": [1, 0]}, "2": {"5.0": [1, 1]}}, m   # (2 learned here + main's 3)
    main()
