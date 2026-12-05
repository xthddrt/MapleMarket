"""account_recover_mac._account: config.local.json's google_account, else on a display of its own (MM_CHROME_DIR) the one
account its Chrome is signed in to (2026-12-05: :7, built without one, sat ~1 h at the launcher's Google sign-in).
Offline: Chrome's Local State faked.

    python tests/test_account_fallback.py      ends with FAILURES: n
"""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import account_recover_mac as ar  # noqa: E402

tmp = tempfile.mkdtemp()
ar.CHROME_DIR = tmp


def state(*names):
    info = {f"P{i}": {"user_name": n} for i, n in enumerate(names)}
    json.dump({"profile": {"info_cache": info}}, open(os.path.join(tmp, "Local State"), "w"))


def account(cfg, own_display=True):
    ar._cfg = lambda: cfg
    os.environ.pop("MM_CHROME_DIR", None)
    if own_display:
        os.environ["MM_CHROME_DIR"] = tmp
    return ar._account()


checks = []
state("a@gmail.com")
checks.append(("config's account wins", account({"google_account": "b@gmail.com"}), "b@gmail.com"))
checks.append(("none in config: Chrome's one account", account({"google_account": ""}), "a@gmail.com"))
checks.append(("not a display of its own: no guess (the desktop's Chrome)", account({}, own_display=False), None))
state("a@gmail.com", "c@gmail.com")
checks.append(("two accounts in Chrome: no guess", account({}), None))
state("")
checks.append(("Chrome signed in to none: None", account({}), None))
os.remove(os.path.join(tmp, "Local State"))
checks.append(("no Local State: None", account({}), None))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"(got {got!r}, want {want!r})")
print("FAILURES:", bad)
