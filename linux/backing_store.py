"""Keeps the contents of every top-level window on a game display while it is covered (X backing store "Always").

Wine asks for none (backing_store NotUseful): brought back to the front, the launcher showed white and drew its page
again slowly, in software (owner, 2026-11-23, :7: "when i switch between the chrome and nexon launcher sometimes nexon
launcher has a white screen the slowly shows the contents"). Xwayland keeps a window's contents when the window asks;
this asks for each window as it is created.

One per display (a lock), for as long as the display is up: started by linux/own_display.sh with every command, it
outlives that command and ends GONE_S after the display has closed for good. It used to end with the command that
started it, so a launcher started by itself (own_display.sh linux/nexon-launcher, which returns once the launcher is up:
NEW_PC_SETUP 4.4, a new display's sign-in) ran with none, and every Google sign-in left it white where Chrome had covered
it: the whole page, or its left part, until something on it changed (owner, 2026-12-03, :5 and :6: "the loading and
drawing isnt working. can you see if theres a fundemental reason why that keeps happening at different steps for the
launcher and fix it for good").

    python3 linux/backing_store.py :7
"""
import fcntl
import os
import sys
import time

from Xlib import X, display, error

DISP = sys.argv[1]
GONE_S = 60   # the display unreachable this long: closed for good (own_display.sh brings a closed one back within 5 s)


def keep(w):
    try:
        w.change_attributes(backing_store=X.Always)
    except error.XError:   # (gone already)
        pass


def main():
    lock = open(os.path.join(os.environ.get("XDG_RUNTIME_DIR") or "/tmp", f"maple-backing-store-{DISP.lstrip(':')}.lock"), "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:   # (this display's is running already)
        return 0
    gone_since = None
    while True:
        try:
            d = display.Display(DISP)
            gone_since = None
            root = d.screen().root
            root.change_attributes(event_mask=X.SubstructureNotifyMask)
            for w in root.query_tree().children:
                keep(w)
            d.sync()
            while True:
                while d.pending_events():
                    e = d.next_event()
                    # (Wine sets its own NotUseful after creating a window: again when it is shown or moved)
                    if e.type in (X.CreateNotify, X.MapNotify, X.ConfigureNotify):
                        keep(e.window)
                d.flush()
                time.sleep(0.05)
        except (error.ConnectionClosedError, error.DisplayError, OSError):   # (the display restarting: again)
            gone_since = gone_since or time.time()
            if time.time() - gone_since >= GONE_S:
                return 0
            time.sleep(2)


if __name__ == "__main__":
    sys.exit(main())
