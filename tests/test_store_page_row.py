"""store.page_row / sync_row: the row a tab's shown page really starts at, from the game server's slots (:8, 2026-12-06:
the Deco tab one row down while the code took it for its top, every drag 5 slots off; once the Equip tab still shown).
The images are :8's inventory window at two of those misses (its anchor at (5, 5)).
Run: python tests/test_store_page_row.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cv2  # noqa: E402
import store  # noqa: E402

FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "inventory")
DECO = cv2.imread(os.path.join(FIX, "deco_row1_20261206.png"))      # Deco, one row down: slots 5-34 shown
EQUIP = cv2.imread(os.path.join(FIX, "equip_not_deco_20261206.png"))  # Equip shown, one piece in its first slot
A = (5, 5)
# Deco's filled slots then (0-based): the 11 on the page one row down, two in the hidden first row, one past the page
HELD = [0, 3, 5, 6, 7, 8, 9, 10, 14, 15, 20, 22, 25, 37]


def test_one_row_down():
    assert store.page_row(DECO, A, HELD) == 1


def test_at_top():
    assert store.page_row(DECO, A, [s - 5 for s in HELD if s >= 5]) == 0


def test_another_tab_shown():
    assert store.page_row(EQUIP, A, HELD) is None


def test_sync_row_sets_the_row_without_input():
    calls = []
    store.sr.grab, store.server_tab = lambda hwnd: DECO, lambda tab: [{"slot": s} for s in HELD]
    store.click_tab = store.wheel_rows = lambda *a: calls.append(a)
    store.sync_row(None, A, "deco")
    assert store.TAB_ROW[0] == 1 and not calls
    assert store.show_slot(None, A, 10) == 10 and calls == [(None, A, -1)]   # (slot 11: the page back up a row first)


def test_sync_row_no_fit_goes_to_the_top():
    calls = []
    store.sr.grab, store.server_tab = lambda hwnd: EQUIP, lambda tab: [{"slot": s} for s in HELD]
    store.click_tab = store.wheel_rows = lambda *a: calls.append(a)
    store.TAB_ROW[0] = 3
    store.sync_row(None, A, "deco")
    assert store.TAB_ROW[0] == 0 and calls == [(None, A, "deco"), (None, A, -store.TAB_TOP_NOTCHES)]


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
