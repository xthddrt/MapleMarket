r"""Live probe (task_args.txt: --script tests\probe_location_clicks_live.py): what the minimap's own -/+ buttons and the
bottom bar's MENU -> CHANGE CHANNEL do when CLICKED (no key pressed: a store window up takes letters into its title,
Esc may close it; owner 2026-10-16: record a store's channel and room automatically, even one set up by hand). Saves a
frame after each click to captures/probe_location_<time>/. Clicks only (one Esc at the end, no store window being up);
the character doesn't move. (Run 1, 14:39: the -/+ guesses at x 79/92 missed, they're at ~111/125; MENU opens the
game menu, MENU again closes it.)"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cv2
import shop_reader as sr
import channel

out = os.path.join(sr.CAPTURE_DIR, "probe_location_" + time.strftime("%Y%m%d_%H%M%S"))
os.makedirs(out, exist_ok=True)
hwnd = sr.find_game_window()
sr.bring_to_front(hwnd)
time.sleep(0.5)


def shot(name):
    f = sr.grab(hwnd)
    cv2.imwrite(os.path.join(out, f"{name}.png"), f)
    print("saved", name, "menu", channel.menu_open(f), "channel window", channel.find_window(f), flush=True)
    return f


def click(x, y):
    sr.click(hwnd, x, y, jitter_x=0, jitter_y=0)
    time.sleep(0.8)


shot("0_before")
click(111, 12); shot("1_minus")
click(111, 12); shot("2_minus_again")
click(125, 12); shot("3_plus")
click(125, 12); shot("4_plus_again")
click(958, 750); f = shot("5_menu")
click(970, 578); f = shot("6_change_channel")
a = channel.find_window(f)
if a is not None:
    print("on channel", channel.on_channel(f, a), flush=True)
sr.press_key("esc")
time.sleep(0.6)
shot("7_after_esc")
print("DONE", out, flush=True)
