"""Where does the wall-clock time go? Runs a script (as __main__) while a thread samples every thread's stack
every 10 ms, then writes the most-sampled code lines (time spent there, sleeps and waits included).

    .venv/bin/python tools/sample_profile.py OUT.txt task_runner.py --mover --rooms 1
"""
import collections
import os
import runpy
import sys
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INTERVAL = 0.01


def main():
    out, script, args = sys.argv[1], sys.argv[2], sys.argv[3:]
    own = collections.Counter()      # innermost project line per sample (where each thread is)
    inclusive = collections.Counter()  # every project function on the stack (counted once per sample)
    samples = collections.Counter()
    done = threading.Event()

    def sampler():
        while not done.is_set():
            for tid, frame in sys._current_frames().items():
                if tid == threading.get_ident():
                    continue
                name = next((t.name for t in threading.enumerate() if t.ident == tid), str(tid))
                samples[name] += 1
                seen, first = set(), None
                f = frame
                while f is not None:
                    path = f.f_code.co_filename
                    if path.startswith(ROOT) and "/.venv/" not in path and "sample_profile" not in path:
                        key = f"{os.path.relpath(path, ROOT)}:{f.f_code.co_name}"
                        if first is None:
                            first = f"{key}:{f.f_lineno}"
                        if key not in seen:
                            seen.add(key)
                            inclusive[(name, key)] += 1
                    f = f.f_back
                own[(name, first or f"(outside project) {frame.f_code.co_name}")] += 1
            time.sleep(INTERVAL)

    t = threading.Thread(target=sampler, daemon=True, name="sampler")
    t.start()
    sys.argv = [script] + args
    sys.path.insert(0, ROOT)
    start = time.time()
    try:
        runpy.run_path(os.path.join(ROOT, script), run_name="__main__")
    finally:
        done.set()
        t.join()
        with open(out, "w") as fh:
            fh.write(f"wall {time.time() - start:.1f}s, {INTERVAL * 1000:.0f} ms samples\n\nsamples per thread:\n")
            for name, n in samples.most_common():
                fh.write(f"  {n * INTERVAL:7.1f}s  {name}\n")
            fh.write("\ninnermost project line (self time, waits included):\n")
            for (name, key), n in own.most_common(60):
                fh.write(f"  {n * INTERVAL:7.1f}s  [{name}] {key}\n")
            fh.write("\nfunctions on the stack (inclusive):\n")
            for (name, key), n in inclusive.most_common(80):
                fh.write(f"  {n * INTERVAL:7.1f}s  [{name}] {key}\n")


if __name__ == "__main__":
    main()
