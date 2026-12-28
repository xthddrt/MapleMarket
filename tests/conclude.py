"""How an offline test ends: its checks compared, "FAILURES: n" on the last line (run_offline.sh goes by it)."""
import sys


def conclude(checks):
    """Each check (name, got, want) printed, then how many failed; the exit code 1 when any did."""
    bad = 0
    for name, got, want in checks:
        ok = got == want
        bad += not ok
        print("ok  " if ok else "FAIL", name, "" if ok else f"| got {got!r}, want {want!r}")
    print("FAILURES:", bad)
    if bad:   # (a test that passes goes on: test_fair_cut.py imports test_fair_smoothing.py)
        sys.exit(1)
