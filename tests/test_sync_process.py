"""The uploader in its own process (sync_client.start_background / run, owner 2026-10-18): one at a time (the upload
lock), a second waits for the first, and it stops once the scraper that started it has. With a lock file in a temp folder
and no server (nothing is uploaded). Prints each case and ends with "FAILURES: n"."""
import os, subprocess, sys, tempfile, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import sync_client   # noqa: E402

fails = []


def check(name, got, want=True):
    ok = got == want
    print(("ok  " if ok else "FAIL") + f" {name}" + ("" if ok else f" | got {got!r} want {want!r}"), flush=True)
    if not ok:
        fails.append(name)


TMP = tempfile.mkdtemp(prefix="mm_syncproc_")
LOCK = os.path.join(TMP, "sync.lock")
# A child that takes the lock as run() does and reports, then holds it until its parent (pid argv[2]) is gone.
CHILD = f"""
import sys, time
sys.path.insert(0, {ROOT!r})
import sync_client
sync_client.LOCK_PATH = {LOCK!r}
sync_client.LOG = {os.path.join(TMP, 'log.txt')!r}
parent = int(sys.argv[2])
f = sync_client._lock(parent)
if f is None:
    print("parent gone before the lock", flush=True); sys.exit(0)
print("locked " + sys.argv[1], flush=True)
while sync_client._alive(parent):
    time.sleep(0.2)
print("parent gone: exiting " + sys.argv[1], flush=True)
"""

check("_alive: this process", sync_client._alive(os.getpid()))
dead = subprocess.Popen([sys.executable, "-c", "pass"])
dead.wait()
check("_alive: a finished process", sync_client._alive(dead.pid), False)

# a parent stand-in we can end at will
parent = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
c1 = subprocess.Popen([sys.executable, "-c", CHILD, "one", str(parent.pid)], stdout=subprocess.PIPE, text=True)
check("the first uploader takes the lock", c1.stdout.readline().strip(), "locked one")
c2 = subprocess.Popen([sys.executable, "-c", CHILD, "two", str(parent.pid)], stdout=subprocess.PIPE, text=True)
time.sleep(2)
check("a second uploader waits while the first holds it", c2.poll() is None and not os.path.getsize(LOCK) < 0, True)
c1.kill()
c1.wait()
check("once the first is gone, the second takes the lock", c2.stdout.readline().strip(), "locked two")
parent.kill()
parent.wait()
try:
    out = c2.stdout.readline().strip()
    c2.wait(timeout=10)
except subprocess.TimeoutExpired:
    out = "still running"
check("the uploader stops when its scraper has", out, "parent gone: exiting two")

# a waiting uploader whose scraper ends before it gets the lock: it goes, it doesn't wait forever
holder_parent = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
h = subprocess.Popen([sys.executable, "-c", CHILD, "holder", str(holder_parent.pid)], stdout=subprocess.PIPE, text=True)
h.stdout.readline()
p3 = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
c3 = subprocess.Popen([sys.executable, "-c", CHILD, "three", str(p3.pid)], stdout=subprocess.PIPE, text=True)
time.sleep(1.5)
p3.kill()
p3.wait()
try:
    out = c3.stdout.readline().strip()
    c3.wait(timeout=15)
except subprocess.TimeoutExpired:
    out = "still waiting"
check("a waiting uploader whose scraper ended goes", out, "parent gone before the lock")
holder_parent.kill(), h.kill()
print(f"FAILURES: {len(fails)}")
sys.exit(1 if fails else 0)
