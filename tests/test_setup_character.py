"""new-to-fm/setup_character.py's screen reading (owner, 2026-12-03: "account for closing the first information popup ...
an OCR style logic to update all the settings"), on mini-4 :8's screens of that morning (tests/fixtures/setup_character:
parts of the client, pasted back where they stood: <what>_<x>_<y>.png): the controls guide's OK from its END CHAT, the
Key Bindings window and the actions on its keys, the options window, its tabs and its Graphic Quality setting; and the
rules a word read is taken by. Prints each check and ends with "FAILURES: n"."""
import os
import sys

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "new-to-fm"))
import setup_character as sc  # noqa: E402

FIX = os.path.join(ROOT, "tests", "fixtures", "setup_character")


def screen(*names):
    """A client frame (1366 x 768) with the fixtures pasted where they stood."""
    f = np.full((768, 1366, 3), 40, np.uint8)
    for n in names:
        img = cv2.imread(os.path.join(FIX, n))
        x, y = (int(v) for v in os.path.splitext(n)[0].split("_")[-2:])
        f[y:y + img.shape[0], x:x + img.shape[1]] = img
    return f


def near(word, x, y, tol=15):
    return word is not None and abs(word[1] - x) <= tol and abs(word[2] - y) <= tol


checks = []
# --- the words read: what each is taken for (as read on mini-4 :8)
checks.append(("MENU read as 'MENI'", sc.find([("MENI", 968, 759)], "MENU") is not None, True))
checks.append(("CANCEL read as 'CAHCEL'", sc.find([("CAHCEL", 832, 616)], "CANCEL", need=0.8) is not None, True))
checks.append(("Graphics read as 'Grareics'", sc.find([("Grareics", 543, 175)], "Graphics") is not None, True))
checks.append(("'Game' and 'Social' aren't the Graphics tab",
               sc.find([("Game", 684, 173), ("Social", 754, 173)], "Graphics"), None))
checks.append(("Very High (Slower Performance) isn't Very Low",
               sc.norm("Very High (Slover Perforrmance)").startswith(sc.VERY_LOW), False))
checks.append(("Very Low (Faster Performance) is", sc.norm("Very Low (Faster Performance)").startswith(sc.VERY_LOW), True))
checks.append(("JUMP read as 'JUme' on a key", sc.holds(["AIt", "JUme"], "JUMP"), True))
checks.append(("ATTACK read as 'BTTACK'", sc.holds(["Ctrl", "BTTACK"], "ATTACK"), True))
checks.append(("a key's letter alone holds no action", (sc.holds(["Shif"], "JUMP"), sc.holds(["C"], "ATTACK")),
               (False, False)))
ws = [("Graphic Quality", 560, 353), ("Very Low (Faster Performance)", 712, 352), ("Background", 560, 377),
      ("Low", 642, 383)]
checks.append(("a setting's value: the words right of its label, on its row", sc.row_text(ws, ws[0]),
               "Very Low (Faster Performance)"))
ws = [("..layout using WASD for movement and", 640, 450), ("or Quickslots.", 600, 470), ("CONFIRM", 760, 520),
      ("CANCEL", 830, 520)]
checks.append(("the key layout box: its CONFIRM, under its text", sc.layout_box(ws), ("CONFIRM", 760, 520)))
checks.append(("CONFIRM with no such text (the options window): not the box",
               sc.layout_box([("CONFIRM", 763, 616), ("CANCEL", 832, 616)]), None))
old = ["the character", "Select a character", "CONFIRM Classic Style", "OK on the controls guide", "chat window -",
       "quick slots hidden", "MENU", "GAME OPTION", "Graphic tab", "Graphic Quality list", "Very Low", "CONFIRM options",
       "Key Bindings", "Alt (Jump)", "Shift", "Ctrl (Attack)", "C", "CONFIRM key bindings"]
checks.append(("--from: every step name of before 2026-12-03 still starts a step",
               all(sc.OLD_NAMES.get(n, n) in sc.STEPS for n in old), True))

# --- the controls guide: OK from its END CHAT, wherever the box stands
checks.append(("the controls guide open: OK at (916, 495) (END CHAT at (430, 489))",
               sc.npc_ok(screen("guide_open_420_470.png")), (916, 495)))
moved = np.full((768, 1366, 3), 40, np.uint8)
moved[470 + 47:520 + 47, 420:960] = cv2.imread(os.path.join(FIX, "guide_open_420_470.png"))
checks.append(("... 47 px lower (the miss of 2026-12-03, the other way): OK 47 px lower", sc.npc_ok(moved), (916, 542)))
checks.append(("closed: no OK", sc.npc_ok(screen("guide_closed_420_470.png")), None))
checks.append(("nothing on the screen: no OK", sc.npc_ok(screen()), None))

# --- Key Bindings: the window by its title bar, the actions on its keys
f = screen("keys_before_186_184.png")
checks.append(("the Key Bindings window at (186, 184)", sc.kb_window(f), (186, 184)))
keys = sc.key_state(f, (186, 184))
checks.append(("before: Jump on Alt, Attack on Ctrl, nothing on Shift or C",
               {k: (sc.holds(v, "JUMP"), sc.holds(v, "ATTACK")) for k, v in keys.items()},
               {"Shift": (False, False), "C": (False, False), "Ctrl": (False, True), "Alt": (True, False)}))
checks.append(("not open: none", sc.kb_window(screen()), None))

# --- the options window
ws = sc.words(screen("options_graphics_416_130.png"), sc.OPTIONS_AREA)
title = sc.options_title(ws)
checks.append(("the OPTIONS window, by its title at (525, 151)", near(title, 525, 151), True))
label = sc.find(ws, "Graphic Quality", need=0.85)
checks.append(("its Graphics tab: Graphic Quality at (560, 353), set to Very High",
               (near(label, 560, 353), sc.norm(sc.row_text(ws, label)).startswith("veryhigh") if label else None),
               (True, True)))
menu = sc.find(sc.words(screen("menu_strip_850_735.png"), sc.MENU_AREA), "MENU")   # (mini-5 :11's status bar, 2026-12-06)
checks.append(("MENU on the status bar, read as it comes (a thin strip, not enlarged)", near(menu, 975, 751, tol=25), True))
game = screen("options_game_416_130.png")
ws = sc.words(game, sc.OPTIONS_AREA)
checks.append(("its Game tab: no Graphic Quality", sc.find(ws, "Graphic Quality", need=0.85), None))
title = sc.options_title(ws) or ("", 525, 151)
tab = sc.find(sc.words(game, (title[1] - 60, title[2] + 8, title[1] + 360, title[2] + 45)), "Graphics")
checks.append(("... its Graphics tab, read at (543, 175)", near(tab, 543, 175), True))
ws = sc.words(game, sc.options_window(title))
checks.append(("... CONFIRM and CANCEL", (near(sc.find(ws, "CONFIRM", need=0.8), 763, 616),
                                          near(sc.find(ws, "CANCEL", need=0.8), 832, 616)), (True, True)))

# --- "Save changes before exit?" (the options window's CANCEL, mini-4 :8 08:07): its OK from its question
ok = sc.save_box_ok(sc.words(screen("save_box_540_330.png"), sc.SAVE_AREA))
checks.append(("'Save changes before exit?': its OK at (734, 411)", ok is not None and abs(ok[0] - 734) <= 6 and
               abs(ok[1] - 411) <= 6, True))
checks.append(("... not on the options window without it", sc.save_box_ok(sc.words(game, sc.SAVE_AREA)), None))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)
sys.exit(1 if bad else 0)
