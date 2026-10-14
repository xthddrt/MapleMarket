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

Status: saved for review later; nothing is automated yet. Until then a login error is left to the owner (the
scraper stops and says so). Before automating steps 1-5, the owner decides which of them may run unattended
(step 4 completes a Google sign-in and an account choice).
