"""Live profile (run through the scheduled task): crawl the room the game is in, under cProfile, and write
where the time went to logs/profile_room.txt (cumulative time per function, and time spent sleeping)."""
import cProfile
import io
import os
import pstats
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import room_crawler
import room_mover
import shop_reader as sr

slept = {"s": 0.0, "n": 0}
_sleep = time.sleep


def counting_sleep(s):
    slept["s"] += s
    slept["n"] += 1
    _sleep(s)


time.sleep = counting_sleep
t0 = time.time()
prof = cProfile.Profile()
prof.enable()
room_mover.main(["--rooms", "1,2"])
prof.disable()
total = time.time() - t0
out = io.StringIO()
pstats.Stats(prof, stream=out).sort_stats("cumulative").print_stats(45)
with open(os.path.join(sr.ROOT, "logs", "profile_room.txt"), "w", encoding="utf-8") as f:
    f.write(f"total {total:.1f}s; time.sleep: {slept['s']:.1f}s in {slept['n']} calls\n")
    f.write(out.getvalue())
print(f"total {total:.1f}s; sleeping {slept['s']:.1f}s in {slept['n']} calls", flush=True)
