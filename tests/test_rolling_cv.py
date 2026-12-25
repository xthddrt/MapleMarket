"""research/bt/rolling_cv.py: ten sections by time, each setting picked on the sections before the one it is scored on."""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "research", "bt"))
import rolling_cv as R  # noqa: E402

FAILURES = 0


def check(name, ok):
    global FAILURES
    FAILURES += not ok
    print(("ok   " if ok else "FAIL ") + name)


t = np.random.default_rng(1).permutation(1000).astype(float)
sec = R.section_of(t)
check("ten sections of as many sales", np.bincount(sec).tolist() == [100] * 10)
check("in time order", all(t[sec == i].max() < t[sec == i + 1].min() for i in range(9)))
check("sales of one moment in one section", len(set(R.section_of([1, 1, 1, 1, 2, 3], 2)[:4])) == 1)

# setting 0 is right in sections 1 to 5, setting 1 from the 6th on: it is picked only once the sections before say so
err = np.stack([np.where(sec < 5, .01, .05), np.where(sec < 5, .05, .01)], 1)
w = np.ones(1000)
r = R.rolling(*R.by_section(err, w, sec))
check("nine tests", len(r["picks"]) == 9)
check("the first pick sees section 1 only", r["picks"][0] == 0)
check("no look ahead: section 6 still by the old setting", r["picks"][4] == 0)
check("the last pick by sections 1 to 9", r["picks"][8] == 0 and R.rolling(*R.by_section(err[:, ::-1], w, sec))["picks"][8] == 1)
check("section 1 is never scored", abs(r["fixed"][0] - R.pct((4 * .01 + 5 * .05), 9)) < 1e-9)
check("the score is the nine tests together", abs(r["miss"] - R.pct((4 * .01 + 5 * .05), 9)) < 1e-9)
big = w.copy()
big[sec == 9] = 1000
check("weighted by mesos", R.rolling(*R.by_section(err, big, sec))["miss"] > r["miss"])
check("only the allowed settings", set(R.rolling(*R.by_section(err, w, sec), allowed=[1])["picks"]) == {1})
print(f"FAILURES: {FAILURES}")
sys.exit(bool(FAILURES))
