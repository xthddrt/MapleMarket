"""An account Nexon has blocked: no more tries for it (owner, 2026-12-05: "why is it stuck ... and why didn't you restart
sooner to get it back live. see if you can improve restart logic"; then "Stop on block box").

mini-5 :8 (chunkyliu168), 2026-12-05 03:29: the game closed mid-crawl, and every login after it showed, over the login
screen,

    This account has been blocked for hacking or unauthorized use of third-party programs.
    This ID has been permanently blocked. You will no longer be able to use this account.
    The game will now close.                                                          [ OK ]

The login read only "login" on that screen and clicked Login under the box every 10-15 s; the runner's own fixes signed
in with Google and pressed PLAY again and again, and the keeper restarted everything 7 times in 2.5 h before giving up.
None of it could help. Now:

  - login._login_try looks for the box first on every look (says_blocked, on the words it reads anyway), saves the
    screen (captures/<day>/failed/<time>_blocked_login.png, never uploaded: a login screen), writes MARK with the
    display's account (note), alerts once (account_blocked) and raises login.AccountBlocked, which no retry catches
    (a BaseException, as SystemExit is): the runner ends (task_runner.py). The box is left up: its OK closes the game.
  - task_runner.py and linux/own_display.sh check at their start and run nothing for a blocked account (no display,
    sandbox, VPN or game); linux/keep_runner.sh looks at every round and ends.
  - A display set to another account since (config.local.json's google_account) isn't held by an earlier account's
    mark. To run the blocked account's display anyway: delete logs/account_blocked.json.

Plain Python, no imports of the game's code: the keeper and own_display.sh run it on its own.

    python account_block.py check      exit 0: not blocked; 3: this checkout's account is blocked (says so)
"""
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
MARK = os.path.join("logs", "account_blocked.json")   # (in the display's checkout, beside its crawl logs)
WORDS = ("hasbeenblocked", "permanentlyblocked", "temporarilyblocked")   # (letters only: OCR read "block ed")
BLOCKED_EXIT = 3


def _letters(text):
    return "".join(c for c in (text or "").lower() if c.isalnum())


def says_blocked(text):
    """True when the words read on the game's screen are Nexon's blocked-account box."""
    t = _letters(text)
    return any(w in t for w in WORDS)


def kind(text):
    """"permanently", "temporarily" or "" (the box's own word)."""
    t = _letters(text)
    return "permanently" if "permanentlyblocked" in t else "temporarily" if "temporarilyblocked" in t else ""


def _account(root):
    try:
        with open(os.path.join(root, "config.local.json"), encoding="utf-8") as f:
            return (json.load(f).get("google_account") or "").strip().lower() or None
    except (OSError, ValueError, AttributeError):
        return None


def note(words, screenshot=None, root=None):
    """The mark written for this checkout's account; returns it."""
    root = root or ROOT
    mark = {"account": _account(root), "at": time.strftime("%Y-%m-%d %H:%M:%S"), "kind": kind(words),
            "screenshot": screenshot, "words": (words or "")[:500]}
    path = os.path.join(root, MARK)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(mark, f, indent=1)
    os.replace(path + ".tmp", path)
    return mark


def current(root=None):
    """The mark when it holds this checkout's account now, else None. A mark that can't be read holds it (a start
    that shouldn't happen is worse than one held back: the owner deletes the file)."""
    root = root or ROOT
    try:
        with open(os.path.join(root, MARK), encoding="utf-8") as f:
            mark = json.load(f)
        if not isinstance(mark, dict):
            raise ValueError("not a mark")
    except FileNotFoundError:
        return None
    except (OSError, ValueError):
        return {"account": None, "at": None, "kind": ""}
    held, now = (mark.get("account") or "").strip().lower() or None, _account(root)
    if held and now and held != now:   # (the display moved on to another account)
        return None
    return mark


def why(mark):
    """A line saying so (no account name: it goes to logs the PCs tab shows)."""
    k = mark.get("kind") or ""
    return (f"Nexon blocked this display's account{' ' + k if k else ''}"
            f"{' at ' + mark['at'] if mark.get('at') else ''} (logs/account_blocked.json)")


def main(argv):
    if argv[:1] == ["check"]:
        mark = current()
        if mark is None:
            return 0
        print(f"{why(mark)}: nothing is started for it; delete that file to start it anyway")
        return BLOCKED_EXIT
    print(__doc__.strip().splitlines()[-1].strip(), file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
