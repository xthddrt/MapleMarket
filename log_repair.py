"""The runner's .jsonl logs mended after a crash (owner, 2026-12-15, "Yes, fix both"): a PC that crashes mid-write
can come back with a run of NUL bytes at a log's end (HOME-2, 2026-12-14 21:54 CST: 688 at buys.jsonl's end), and the
next line is written after them. Every reader skips a line json.loads refuses, so order 5266's buy (Brown Guiltian,
71,888) was read as "not seen" and left out of Illusionists' ledger.

Each run of NULs is overwritten in place, at the same length: spaces (json.loads reads a line's leading spaces), the
first a newline when the run follows a line cut short. In place and the same size, so a process appending to the log
meanwhile loses nothing. The runner does it at its start (task_runner.py); by hand: python log_repair.py [logs folder]
"""
import glob
import os
import sys


def repair(path):
    """The runs of NUL bytes in one file overwritten (above); returns how many."""
    with open(path, "r+b") as f:
        data = f.read()
        n, i = 0, data.find(b"\0")
        while i != -1:
            j = i
            while j < len(data) and data[j] == 0:
                j += 1
            f.seek(i)
            f.write((b" " if i == 0 or data[i - 1] == 10 else b"\n") + b" " * (j - i - 1))
            n, i = n + 1, data.find(b"\0", j)
    return n


def repair_all(folder):
    """{file name: runs fixed} for the folder's .jsonl logs that had any."""
    out = {}
    for p in sorted(glob.glob(os.path.join(folder, "*.jsonl"))):
        try:
            n = repair(p)
        except OSError:
            continue
        if n:
            out[os.path.basename(p)] = n
    return out


if __name__ == "__main__":
    folder = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs")
    print(repair_all(folder) or "nothing to mend")
