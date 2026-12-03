"""sync_client.run: when its scraper (parent) has stopped, one last upload before it ends, so the shared skip
(/api/known_shops) has that scraper's last readings at once (2026-11-15: 38 rows waited for the next run).
Offline: the upload and the parent are faked.

    python tests/test_sync_final.py      ends with FAILURES: n
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import sync_client as sc  # noqa: E402

checks, rounds = [], []
saved = (sc.load_config, sc._lock, sc._alive, sc.sync_once, sc.say, sc.time.sleep)
try:
    sc.load_config, sc._lock, sc.say = (lambda: {"interval_s": 0}), (lambda parent: object()), (lambda *a: None)
    sc.time.sleep = lambda s: None
    alive = iter([True, False])   # one normal round, then the scraper is gone
    sc._alive = lambda pid: next(alive)
    sc.sync_once = lambda cfg, acc: rounds.append("upload")
    sc.run(parent=123)
    checks.append(("a normal round, then one last upload when the scraper has stopped", rounds, ["upload", "upload"]))
    def down(cfg, acc):
        raise OSError("server down")
    sc._alive, sc.sync_once = (lambda pid: False), down
    checks.append(("the last upload failing: it ends quietly (the rows wait in market.db)", sc.run(parent=123), None))
    if sys.platform != "win32":   # stopped by SIGTERM with its scraper (systemctl stop on the scope; 2026-12-02)
        import signal
        handler = signal.getsignal(signal.SIGTERM)
        try:
            rounds.clear()
            sc._alive, sc.sync_once = (lambda pid: True), (lambda cfg, acc: rounds.append("upload"))
            sc.time.sleep = lambda s: os.kill(os.getpid(), signal.SIGTERM)
            sc.run(parent=123)
            checks.append(("SIGTERM between rounds: one last upload, then it ends", rounds, ["upload", "upload"]))
            rounds.clear()
            def cut(cfg, acc):   # (the signal in the middle of a round: that round is redone whole)
                rounds.append("upload")
                if len(rounds) == 1:
                    os.kill(os.getpid(), signal.SIGTERM)
            sc.sync_once = cut
            sc.run(parent=123)
            checks.append(("SIGTERM in a round: the last upload still made", rounds, ["upload", "upload"]))
        finally:
            signal.signal(signal.SIGTERM, handler)
finally:
    sc.load_config, sc._lock, sc._alive, sc.sync_once, sc.say, sc.time.sleep = saved

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)
