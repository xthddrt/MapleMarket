"""linux/bind_account.py: a new display tied to the account its Chrome signed in to, its build's identity kept for it (owner,
2026-12-30: "why is there such a long delay ... fix that as well"). Offline: a made-up home folder.

    python tests/test_bind_account.py      ends with FAILURES: n
"""
import json
import os
import subprocess
import sys
import tempfile

from conclude import conclude

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
home = tempfile.mkdtemp()


def put(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(data if isinstance(data, str) else json.dumps(data))


def run(*args):
    p = subprocess.run([sys.executable, os.path.join(ROOT, "linux", "bind_account.py"), *args], capture_output=True,
                       text=True, env={**os.environ, "HOME": home})
    return p.returncode, (p.stdout + p.stderr).strip()


S, C = f"{home}/.config/maple-sandbox-17", f"{home}/MapleMarket-17/config.local.json"
put(f"{home}/.config/google-chrome-maple-17/Default/Preferences", {"account_info": [{"email": "New.Person@gmail.com"}]})
put(f"{S}/id/default/identity.json", {"account": "", "machine_guid": "g1"})
put(f"{S}/google_account", "\n")
put(f"{S}/marker-owner", "\n")
put(C, {"machine": "mini-2-22", "google_account": ""})
dry = run("17", "--dry-run")
dry_kept = os.path.isdir(f"{S}/id/default")
first = run("17")
ident = json.load(open(f"{S}/id/new.person@gmail.com/identity.json"))
again = run("17")
put(f"{home}/.config/google-chrome-maple-18/Default/Preferences", {"account_info": [{"email": "b@gmail.com"}]})
put(f"{home}/.config/maple-sandbox-18/id/a@gmail.com/identity.json", {"account": "a@gmail.com"})
put(f"{home}/MapleMarket-18/config.local.json", {"google_account": "a@gmail.com"})
put(f"{home}/.config/google-chrome-maple-19/Default/Preferences", {"account_info": []})
checks = [
    ("a dry run changes nothing", (dry[0], dry_kept, "would:" in dry[1]), (0, True, True)),
    ("the build's identity kept for the account, its values unchanged", (first[0], os.path.isdir(f"{S}/id/default"),
                                                                         ident), (0, False, {"account": "new.person@gmail.com", "machine_guid": "g1"})),
    ("the sandbox's and the runner's account set", (open(f"{S}/google_account").read(), open(f"{S}/marker-owner").read(),
                                                    json.load(open(C))["google_account"]),
     ("new.person@gmail.com\n", "new.person@gmail.com\n", "new.person@gmail.com")),
    ("done again: nothing changes", (again[0], "already" in again[1]), (0, True)),
    ("another account's display: refused", (run("18")[0], "another account" in run("18")[1]), (1, True)),
    ("Chrome signed in to no account: refused", run("19")[0], 1),
]
conclude(checks)
