"""linux/pull_main.sh pulls main over the runner's learned portal spots (owner, 2026-11-29: "why is wayland 6 down again.
and still not restarted"): a checkout whose only local edit is templates/portal_dots_linux.json, with main changing the
same file, gets main and keeps its counts added onto main's; any other local edit main touches still blocks the pull.
Offline, on throwaway git repositories.

    python tests/test_pull_learned_dots.py      ends with FAILURES: n
"""
import json
import os
import shutil
import subprocess
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = "templates/portal_dots_linux.json"
checks = []


def git(d, *a):
    return subprocess.run(["git", "-C", d, *a], capture_output=True, text=True, check=True).stdout.strip()


def write(d, path, data):
    os.makedirs(os.path.dirname(os.path.join(d, path)), exist_ok=True)
    with open(os.path.join(d, path), "w") as f:
        f.write(data if isinstance(data, str) else json.dumps(data, indent=1))


def setup():
    t = tempfile.mkdtemp()
    origin, a, b = (os.path.join(t, n) for n in ("origin.git", "a", "b"))
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", origin], check=True)
    subprocess.run(["git", "clone", "-q", origin, a], check=True, capture_output=True)
    for p in ("linux/pull_main.sh", "tools/portal_dots_merge.py"):
        os.makedirs(os.path.dirname(os.path.join(a, p)), exist_ok=True)
        shutil.copy2(os.path.join(ROOT, p), os.path.join(a, p))
    write(a, D, {"8": {"71.0": [23, 0]}})
    write(a, "other.txt", "1")
    for c in (("config", "user.email", "t@t"), ("config", "user.name", "t"), ("checkout", "-q", "-b", "main"),
              ("add", "-A"), ("commit", "-qm", "base"), ("push", "-q", "origin", "main")):
        git(a, *c)
    subprocess.run(["git", "clone", "-q", origin, b], check=True, capture_output=True)
    return t, a, b


def push_main(a, dots, other=None):
    write(a, D, dots)
    if other is not None:
        write(a, "other.txt", other)
    git(a, "commit", "-qam", "main moves")
    git(a, "push", "-q", "origin", "main")


def pull(b):
    return subprocess.run(["bash", os.path.join(b, "linux/pull_main.sh")], capture_output=True, text=True).stdout


# the learned spots the only edit: pulled, counts kept onto main's
t, a, b = setup()
push_main(a, {"8": {"71.0": [30, 0]}, "19": {"71.5": [5, 1]}})
write(b, D, {"8": {"71.0": [24, 1], "70.0": [0, 1]}})
out = pull(b)
checks.append(("learned spots only: main pulled", git(b, "rev-parse", "HEAD") == git(a, "rev-parse", "HEAD"), True))
checks.append(("... the counts: main's + ours - base", json.load(open(os.path.join(b, D))),
               {"8": {"71.0": [31, 1], "70.0": [0, 1]}, "19": {"71.5": [5, 1]}}))
checks.append(("... still an uncommitted edit", git(b, "status", "--porcelain", "--untracked-files=no"), f"M {D}"))
checks.append(("... the log says so", "learned portal spots carried" in out, True))
shutil.rmtree(t)

# another local edit main touches too: not pulled, the spots untouched
t, a, b = setup()
push_main(a, {"8": {"71.0": [30, 0]}}, other="2")
write(b, D, {"8": {"71.0": [24, 1]}})
write(b, "other.txt", "mine")
before = git(b, "rev-parse", "HEAD")
out = pull(b)
checks.append(("another edit too: not pulled", (git(b, "rev-parse", "HEAD") == before, "not pulled" in out), (True, True)))
checks.append(("... the spots as they were", json.load(open(os.path.join(b, D))), {"8": {"71.0": [24, 1]}}))
shutil.rmtree(t)

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"(got {got!r}, want {want!r})")
print("FAILURES:", bad)
