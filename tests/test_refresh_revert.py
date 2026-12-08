"""deploy/setup_refresh_server.py's switch to a new model and back, on a made-up server folder here (its commands run by
bash with /srv/market moved into a temp folder; sudo, systemctl, journalctl and chown stand-ins): a seed before the new
code's install is refused; a state of another model is refused; the seed keeps the server's own state and Fair tab
files beside; --revert puts those and --backup's code back, leaves a website file someone else deployed since alone,
and takes the first seed's kept state, not a later one's. Ends with "FAILURES: n".

    python tests/test_refresh_revert.py
"""
import os
import sqlite3
import stat
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "deploy"))
import setup_refresh_server as M  # noqa: E402

TMP = tempfile.mkdtemp()
SRV, BIN, LOG = os.path.join(TMP, "srv"), os.path.join(TMP, "bin"), os.path.join(TMP, "systemctl.log")
os.makedirs(BIN)
for name, body in (("sudo", 'exec "$@"'), ("chown", "exit 0"), ("journalctl", "exit 0"),
                   ("systemctl", f'echo "$@" >> {LOG}; if [ "$1" = is-active ]; then echo active; fi'),
                   ("sqlite3", f'exec {sys.executable} -c "import sqlite3, sys; '
                               f'print(sqlite3.connect(sys.argv[1], uri=True).execute(sys.argv[2]).fetchone()[0])" "$@"'),
                   ("run", f'cmd=${{1//\\/srv\\/market/{SRV}}}; cmd=${{cmd//\\/tmp\\/mm_lean_seed/{TMP}/mm_lean_seed}}; '
                           f'PATH={BIN}:$PATH exec bash -c "$cmd"')):
    with open(os.path.join(BIN, name), "w") as fh:
        fh.write("#!/bin/bash\n" + body + "\n")
    os.chmod(os.path.join(BIN, name), os.stat(os.path.join(BIN, name)).st_mode | stat.S_IXUSR)
M.SSH = [os.path.join(BIN, "run")]


def put(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as fh:
        fh.write(text)


def state(folder, mark, model=None):
    os.makedirs(folder, exist_ok=True)
    st = sqlite3.connect(os.path.join(folder, M.STATE_FILE))
    st.executescript("CREATE TABLE meta (k TEXT PRIMARY KEY, v TEXT); CREATE TABLE grp (key TEXT PRIMARY KEY, g TEXT);")
    st.executemany("INSERT INTO meta VALUES (?, ?)", [("mark", mark)] + ([("model", f'"{model}"')] if model else []))
    st.commit()
    st.close()


def mark(path):
    st = sqlite3.connect(path)
    try:
        return st.execute("SELECT v FROM meta WHERE k = 'mark'").fetchone()[0]
    finally:
        st.close()


def read(rel):
    with open(os.path.join(SRV, rel)) as fh:
        return fh.read()


def fails(fn, *a):
    try:
        fn(*a)
    except (SystemExit, subprocess.CalledProcessError):
        return True
    return False


# the server as it runs now: the code before (no MODEL), its state and Fair tab files
state(os.path.join(SRV, "lean"), "old")
for rel, text in (("data/fair_web/items.json", "old"), ("data/fair_web/hist/1.json", "old"), ("refresh/research/lean/sales_fair.py", "# the code before\n"),
                  ("refresh/equip_feed.py", "old"), ("refresh/.venv-research/keep", "packages"), ("app/equip_feed.py", "old"),
                  ("app/review/fair.html", "old"), ("app/central_server.py", "v1")):
    put(os.path.join(SRV, rel), text)
# what a refresh here made: this checkout's model, and one of another
NEW, OTHER, OUT = os.path.join(TMP, "new_state"), os.path.join(TMP, "other_state"), os.path.join(TMP, "out")
state(NEW, "new", M.model())
state(OTHER, "other", "some_model")
put(os.path.join(OUT, "fair_web", "items.json"), "new")
put(os.path.join(OUT, "fair_web", "hist", "1.json"), "new")
lean, checks = os.path.join(SRV, "lean"), []
kept = lambda: sorted(f for f in os.listdir(lean) if ".before-" in f)   # noqa: E731

checks.append(("a seed before the new code's install is refused", fails(M.seed, NEW, OUT), True))
checks.append(("... nothing moved, the timer not stopped", (mark(os.path.join(lean, M.STATE_FILE)), kept(), os.path.exists(LOG)), ("old", [], False)))
M.backup()
code = os.path.join(SRV, "kept", os.listdir(os.path.join(SRV, "kept"))[0])
checks.append(("the backup holds both codes", sorted(os.listdir(code)), ["app.tgz", "refresh.tgz"]))
# the install and the website's push, as they change the server; then someone else's deploy of another website file
with open(os.path.join(ROOT, "research", "lean", "sales_fair.py")) as fh:
    put(os.path.join(SRV, "refresh/research/lean/sales_fair.py"), fh.read())
for rel in ("refresh/equip_feed.py", "refresh/fair_formula.py", "app/equip_feed.py", "app/fair_formula.py", "app/review/fair.html"):
    put(os.path.join(SRV, rel), "new")
put(os.path.join(SRV, "app/central_server.py"), "v2")
checks.append(("a state of another model is refused", fails(M.seed, OTHER, OUT), True))
M.seed(NEW, OUT)
first = kept()
checks.append(("the seed: the new state and Fair tab files in, the server's own kept beside",
               (mark(os.path.join(lean, M.STATE_FILE)), read("data/fair_web/items.json"), len(first), mark(os.path.join(lean, first[0]))),
               ("new", "new", 1, "old")))
time.sleep(1.1)
M.seed(NEW, OUT)   # (a second seed keeps the first one's new state beside: not what a revert may take)
checks.append(("a second seed keeps its own beside, the first one's untouched", (len(kept()), mark(os.path.join(lean, first[0]))), (2, "old")))
open(LOG, "w").close()
M.revert()
checks.append(("the revert: the state and Fair tab files of before the first seed", (mark(os.path.join(lean, M.STATE_FILE)), read("data/fair_web/items.json"),
                                                                                     read("data/fair_web/hist/1.json")), ("old", "old", "old")))
checks.append(("... the refresh job's code of before, its packages left", (read("refresh/research/lean/sales_fair.py"), read("refresh/equip_feed.py"),
                                                                          read("refresh/.venv-research/keep")), ("# the code before\n", "old", "packages")))
checks.append(("... the website's two files of before, someone else's deploy left", (read("app/equip_feed.py"), read("app/review/fair.html"),
                                                                                    read("app/central_server.py")), ("old", "old", "v2")))
checks.append(("... the new state kept beside, nothing deleted", sorted(mark(os.path.join(lean, f)) for f in os.listdir(lean) if ".new-" in f), ["new"]))
with open(LOG) as fh:
    checks.append(("... both refresh jobs stopped first, started last", fh.read().splitlines(),
                   ["stop mm-refresh-fair.timer mm-refresh-fair.service mm-refresh-tabs.path mm-refresh-tabs.service", "restart market",
                    "start mm-refresh-fair.service", "start mm-refresh-fair.timer mm-refresh-tabs.path", "is-active market"]))
# a second revert would take the second seed's kept state: this model's own, which the code before would spoil
checks.append(("a second revert onto this model's own state is refused, nothing moved", (fails(M.revert), mark(os.path.join(lean, M.STATE_FILE))),
               (True, "old")))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)
