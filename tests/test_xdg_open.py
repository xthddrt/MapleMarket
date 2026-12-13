"""linux/xdg-open: Google's sign-in page handed to a game display's Chrome in English (hl=en), whatever the account's own
language (mini-10 :7, 2026-12-13: an account set to Chinese showed "登入 - Google 帳戶", which account_recover_mac never
took for the sign-in page). Offline: a stand-in google-chrome records the URL it was given.

    .venv/bin/python tests/test_xdg_open.py
"""
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FAILURES = 0


def check(name, got, want):
    global FAILURES
    ok = got == want
    FAILURES += not ok
    print(f"{'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f"\n     got  {got!r}\n     want {want!r}"))


def opened(url, display=":7"):
    """The arguments the stand-in google-chrome got (None: not started)."""
    with tempfile.TemporaryDirectory() as tmp:
        os.makedirs(os.path.join(tmp, "repo", "linux"))
        os.makedirs(os.path.join(tmp, "repo", "logs"))
        os.makedirs(os.path.join(tmp, "bin"))
        script = os.path.join(tmp, "repo", "linux", "xdg-open")
        shutil.copy(os.path.join(ROOT, "linux", "xdg-open"), script)
        out = os.path.join(tmp, "args")
        chrome = os.path.join(tmp, "bin", "google-chrome")
        with open(chrome, "w") as f:
            f.write(f'#!/bin/bash\nprintf "%s\\n" "$@" > "{out}"\n')
        os.chmod(chrome, 0o755)
        env = {"PATH": f"{tmp}/bin:/usr/bin:/bin", "HOME": tmp, "DISPLAY": display}
        subprocess.run(["bash", script, url], env=env, timeout=30)
        if not os.path.exists(out):
            return None
        return open(out).read().splitlines()


def url_of(args):
    return args[-1] if args else None


A = "https://accounts.google.com/o/oauth2/v2/auth?client_id=1-a.apps&redirect_uri=http%3A%2F%2F127.0.0.1%3A5000&scope=openid"
check("an OAuth page: hl=en added", url_of(opened(A)), A + "&hl=en")
check("its own hl replaced", url_of(opened(A + "&hl=zh-TW&x=1")), A + "&hl=en&x=1")
check("hl first in the query replaced", url_of(opened("https://accounts.google.com/signin?hl=zh-TW&continue=1")),
      "https://accounts.google.com/signin?hl=en&continue=1")
check("no query: ?hl=en", url_of(opened("https://accounts.google.com/signin")), "https://accounts.google.com/signin?hl=en")
check("a #fragment stays last", url_of(opened("https://accounts.google.com/signin?a=1#frag")),
      "https://accounts.google.com/signin?a=1&hl=en#frag")
check("a lookalike key (xhl=) left alone", url_of(opened("https://accounts.google.com/signin?xhl=zh")),
      "https://accounts.google.com/signin?xhl=zh&hl=en")
check("the redirect back to the launcher unchanged", url_of(opened("http://127.0.0.1:5000/cb?code=1")),
      "http://127.0.0.1:5000/cb?code=1")
check("display :12 too", url_of(opened(A, ":12")), A + "&hl=en")
check("the display's own Chrome folder", any(a.endswith("google-chrome-maple-7") for a in opened(A) if "user-data-dir" in a), True)
check("another page on a game display: not opened", opened("https://www.nexon.com/"), None)

print(f"FAILURES: {FAILURES}")
sys.exit(1 if FAILURES else 0)
