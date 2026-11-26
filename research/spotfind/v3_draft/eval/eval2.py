"""The current rule (store.count_free on the entrance view's sign points) and room_space on the same looks."""
import json, sys, collections
sys.path.insert(0, sys.argv[2])
import numpy as np
import room_space as R
import store
S = sys.argv[1]
L = [json.loads(l) for l in open(S + "/looks.jsonl")]
A = (1, 2, 3, 4, 5, 6, 13, 14, 15, 16)
OFF = lambda room: (-306, -452) if room in A else (-591, 976)   # (room_views.json: every PC's, within a px sideways)
out = []
for i, l in enumerate(L):
    st = [(s[1], s[2]) for s in l["shops"] if s[5] <= 3]
    o = OFF(l["room"])
    old = store.count_free(l["room"], [(x - o[0], y - o[1]) for x, y in st])
    sp = R.spots(l["room"], st)
    out.append([l["ch"], l["room"], l["t"], len(st), old, len(sp), R.count(l["room"], st, width=0), [[x, y, w] for x, y, w in sp]])
json.dump(out, open(S + "/counts.json", "w"))
print("looks", len(out), "old rule knows", sum(o[4] is not None for o in out))
