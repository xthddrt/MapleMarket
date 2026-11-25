"""Keeps the contents of every top-level window on a game display while it is covered (X backing store "Always").

Wine asks for none (backing_store NotUseful): brought back to the front, the launcher showed white and drew its page
again slowly, in software (owner, 2026-11-23, :7: "when i switch between the chrome and nexon launcher sometimes nexon
launcher has a white screen the slowly shows the contents"). Xwayland keeps a window's contents when the window asks;
this asks for each window as it is created. Started by linux/own_display.sh; ends with it.

    python3 linux/backing_store.py :7
"""
import os
import sys
import time

from Xlib import X, display, error

DISP = sys.argv[1]
PARENT = os.getppid()


def keep(w):
    try:
        w.change_attributes(backing_store=X.Always)
    except error.XError:   # (gone already)
        pass


while os.getppid() == PARENT:
    try:
        d = display.Display(DISP)
        root = d.screen().root
        root.change_attributes(event_mask=X.SubstructureNotifyMask)
        for w in root.query_tree().children:
            keep(w)
        d.sync()
        while os.getppid() == PARENT:
            while d.pending_events():
                e = d.next_event()
                # (Wine sets its own NotUseful after creating a window: again when it is shown or moved)
                if e.type in (X.CreateNotify, X.MapNotify, X.ConfigureNotify):
                    keep(e.window)
            d.flush()
            time.sleep(0.05)
    except (error.ConnectionClosedError, error.DisplayError, OSError):   # (the display restarting: again)
        time.sleep(2)
