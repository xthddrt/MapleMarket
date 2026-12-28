"""The quick slots kept hidden (owner, 2026-12-01): the panel of 8 keys (Shift, Ins, Hm, Pup, Ctrl, Del, End, Pdn) over the
bottom right of the map, above the bar. Every login shows it again, so it is hidden after each one, with the chat box
(login._login_try). The red button at the right end of the bar's icons toggles it: a down arrow while the panel is shown,
an up arrow while it's hidden."""
import os

import cv2

import chat_box

DOWN = cv2.imread(os.path.join(chat_box.T, "quickslot_button_down.png"))   # the panel shown
UP = cv2.imread(os.path.join(chat_box.T, "quickslot_button_up.png"))       # the panel hidden
REGION = (1020, 690, 1100, 740)   # where the button is (x0, y0, x1, y1): at (1064, 715) on this client


def state(frame):
    """("shown" | "hidden" | None, the button's top-left)."""
    return chat_box.look(frame, REGION, {"hidden": UP, "shown": DOWN})


def keep_hidden(hwnd, log=print, wait_s=0.0):
    """Hide the quick slots if they're shown (chat_box.put_away). Their state after: "hidden", "shown" if they wouldn't,
    None."""
    return chat_box.put_away(hwnd, state, "shown", DOWN, "the quick slots are shown: hiding them (the red arrow)",
                             "quick slots", log, wait_s)
