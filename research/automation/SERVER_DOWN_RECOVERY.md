# Recovering the Mac after a server-down / login error (to automate later)

Owner, 2026-10-14: when the game shows a login error after a disconnect ("Unable to connect to the game server.
Please try again later." or "That ID is already logged in. Please try again later."), the fix on the Mac is:

1. close the MapleStory client;
2. close the Nexon launcher;
3. open the Nexon launcher again;
4. click Sign in, then "Sign in with Google", and pick the Mac's account (the owner's sallyliu168 Google account);
5. back in the launcher, click Play on MapleStory Classic;
6. in the game, log in as usual (login.py does this part already).

A recording of the owner doing it (whole screen, every click, keys only while the game is in front) is kept on the
Mac only, not in git (it shows the Google sign-in): `captures/desktop_20261014_031501/` (frames + events.jsonl; 175
frames, 26 clicks; paused part way by the owner). Made with `tests/record_desktop_mac_live.py`.

Status (2026-10-14): automated with the owner's go-ahead: `account_recover.py` (Windows) and `account_recover_mac.py`
(the Mac, the sallyliu168 account), live-tested; used when stuck, every 12 h of play (client_refresh.py), and by the
login when the game won't let us in.

## The maintenance popup (2026-10-15 09:00, the Mac)

At the game's maintenance the game's window is replaced by a small window of the game app (on the Mac: app
"MapleStory Classic World", title "MapleStory", 344 x 175 points), picture `templates/maintenance_popup_mac.png`:

    You cannot access the game for one of the following reasons:
    1)The game world is down for maintenance
    2)You are accessing the game from a banned IP
    3)Your internet connection is not stable
    Please refer to the homepage for more information.
                    [ website ]   [ close ]

What the runner does (owner, 2026-10-15: "try every half hour until you get in", not waiting for the owner):
`maintenance.py` recognizes it (OCR: "down for maintenance" / "cannot access the game"), saves its picture
(`captures/<day>/maintenance/`), alerts ("game_popup") and clicks "close" (never "website"). The scraper's pause ends
at once when the game window is gone (shop_reader), a buyer/seller looks for the gone window each pass (task_runner);
`login.ensure_in_game` closes the popup on every try and opens the launcher at once; a popup after PLAY has the launcher
quit and opened again (account_recover_mac._launch, LAUNCH_TRIES). The popup alone isn't taken for a maintenance (its
reasons 2 and 3); the launcher's "The game is currently under maintenance" is: the next try is then at :10 or :40, for
as long as it takes (2026-12-17, OWNER_DECISIONS 272-273). Else 5 tries, then 5 minutes. The Mac's window finder
never takes a window under 500 x 300 for the game. Windows: not handled by maintenance.py yet (find() is Mac-only).
