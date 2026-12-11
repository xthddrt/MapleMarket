"""The owner's Gmail exits (owner, 2026-12-11: "track which ip address i am using so i know if i run into a problem with
that ip address we won't try it again"; "in the record it can also show which email i made on which ip address"):
tools/gmail_ips.py's record, the Gmail made on each exit, an exit marked bad (the list, and exit 3 when it comes again),
and linux/vpn_netns.sh's gmail_bad on that list. Temp folder, no VPN, no network.

    python tests/test_gmail_ips.py      ends with FAILURES: n
"""
import contextlib
import io
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import gmail_ips as g   # noqa: E402

TMP = tempfile.mkdtemp(prefix="mm_gmail_ips_")
g.STATE = os.path.join(TMP, "state")
g.RECORD = os.path.join(g.STATE, "gmail_ips.jsonl")
g.BAD = os.path.join(g.STATE, "gmail_bad_ips.txt")
os.makedirs(os.path.join(TMP, "logs"))
g.READABLE = os.path.join(TMP, "logs", "gmail_ips.txt")
exit_now = {"v": ("198.51.100.7", "198.51.100.7", "CA halifax")}
g.exit_of = lambda n: exit_now["v"]

checks = []


def run(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        rc = g.main(list(argv))
    return rc, out.getvalue()


rc, out = run("now", "13")
checks.append(("an attempt noted: exit 0, its IP and place said", (rc, "198.51.100.7 (CA halifax)" in out), (0, True)))
rc, out = run("made", "first.try@example.com")
checks.append(("the Gmail made goes to the newest attempt's exit", (rc, "first.try@example.com" in out), (0, True)))
checks.append(("no bad list while nothing is bad", open(g.BAD).read(), ""))

exit_now["v"] = ("203.0.113.9", "203.0.113.8", "CA toronto")
run("now", "13", "--note", "second")
rc, out = run("bad", "--note", "phone check refused")
checks.append(("bad: the newest attempt's exit, both its IPs on the list", sorted(open(g.BAD).read().split()),
               ["203.0.113.8", "203.0.113.9"]))

rc, out = run("now", "13")
checks.append(("the bad exit again: exit 3, said", (rc, "problem" in out), (3, True)))
exit_now["v"] = ("198.51.100.7", "198.51.100.7", "CA halifax")
rc, out = run("now", "13")
checks.append(("a good exit again: exit 0, its Gmail named", (rc, "first.try@example.com" in out), (0, True)))

rc, out = run("list")
text = open(g.READABLE).read()
checks.append(("list: each exit once, oldest first", [line.split()[0] for line in out.splitlines() if line[:1].isdigit()],
               ["198.51.100.7", "203.0.113.9"]))
checks.append(("list: the Gmail by its exit, the problem with its note",
               ("Gmail made: first.try@example.com" in out, "phone check refused" in out, "PROBLEM" in out), (True, True, True)))
checks.append(("the readable copy is the list", text, out))

rc, out = run("made", "other@example.com", "--ip", "203.0.113.9")
checks.append(("made --ip: on that exit", "other@example.com" in open(g.READABLE).read().split("203.0.113.9")[1], True))

# -- linux/vpn_netns.sh's gmail_bad on that file
src = open(os.path.join(ROOT, "linux", "vpn_netns.sh")).read()
fn = next(line for line in src.splitlines() if line.startswith("gmail_bad()"))
r = subprocess.run(["bash", "-c", f'GMAIL_BAD_FILE={g.BAD}\n{fn}\nfor ip in 203.0.113.9 203.0.113.8 198.51.100.7 '
                    f'203.0.113.90 ""; do gmail_bad "$ip" && echo y || echo n; done'], capture_output=True, text=True)
checks.append(("vpn_netns.sh gmail_bad: listed ones only, whole lines", r.stdout.split(), ["y", "y", "n", "n", "n"]))
checks.append(("vpn_netns.sh: its file is the tool's",
               "/.local/state/maplemarket/gmail_bad_ips.txt" in next(l for l in src.splitlines() if l.startswith("GMAIL_BAD_FILE=")),
               True))
checks.append(("vpn_netns.sh: resume and connect both ask gmail_bad", src.count('gmail_bad "$ip"'), 3))
rc, out = run("anywhere", "13", "on")
on_file = g.anywhere_file(13)
checks.append(("anywhere on: the tunnel's file is there", os.path.exists(on_file), True))
fn = next(line for line in src.splitlines() if line.startswith("allowed_cc()"))
def allowed(file):
    r = subprocess.run(["bash", "-c", f'VPN_COUNTRIES="CA"\nGMAIL_ANYWHERE={file}\n{fn}\nfor cc in CA GB ""; do '
                        f'allowed_cc "$cc" && echo y || echo n; done'], capture_output=True, text=True)
    return r.stdout.split()
checks.append(("vpn_netns.sh allowed_cc with the file: any country, none still refused", allowed(on_file), ["y", "y", "n"]))
checks.append(("vpn_netns.sh: its file is the tool's",
               "/.local/state/maplemarket/gmail_anywhere_$NS" in next(l for l in src.splitlines() if l.startswith("GMAIL_ANYWHERE=")),
               True))
run("anywhere", "13", "off")
checks.append(("anywhere off: the file gone, only VPN_COUNTRIES", (os.path.exists(on_file), allowed(on_file)), (False, ["y", "n", "n"])))
syntax = subprocess.run(["bash", "-n", os.path.join(ROOT, "linux", "vpn_netns.sh")], capture_output=True, text=True)
checks.append(("vpn_netns.sh parses (bash -n)", (syntax.returncode, syntax.stderr), (0, "")))

fails = 0
for name, got, want in checks:
    ok = got == want
    fails += not ok
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f": got {got!r}, want {want!r}"))
print(f"FAILURES: {fails}")
sys.exit(1 if fails else 0)
