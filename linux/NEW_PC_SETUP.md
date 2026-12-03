# New Linux PC: from nothing to a running scraper or buyer

The short path. The details and the reasons are in `linux/RUN_ON_OWN_DISPLAY.md` and `LINUX_PORT.md`.
Steps marked **owner** need the owner's hands: passwords, approvals, the token.

## 1. The PC (once)

- Ubuntu with GNOME on **Wayland**. Under Settings, set Screen Blank to Never, Automatic Suspend to Off and Screen Lock to off.
- Power mode **Performance** (Settings > Power, or `powerprofilesctl set performance`; it stays set across reboots).
  On a 4-core i5-6500T the cores went from 2.6 to 2.8 GHz with the game, the runner and its OCR running.
- Intel graphics (i915): a longer preemption timeout for the render engine, 640 ms to 5 s, kept across reboots:
  ```
  sudo cp linux/i915-preempt-timeout.service /etc/systemd/system/ && sudo systemctl enable --now i915-preempt-timeout.service
  ```
  Check: `cat /sys/class/drm/card*/engine/rcs0/preempt_timeout_ms` prints `5000`. See the GPU hang under step 6.
- **Network, for the lowest latency** (owner, 2026-11-29: "make sure we are doing this for all new setups"):
  - **A wired Ethernet cable to the router**, whenever the PC can have one. Linux-A, linux-B, Mini-4, Mini-5 and
    richard-linux-6 are wired: the router answers in about 1 ms, and AWS Oregon, where the game's servers are, in
    about 40 ms.
  - **On Wi-Fi, turn power saving off.** With it on, the card dozes between packets, and a game's few packets a second
    keep waking it. linux-home-2's Realtek RTL8852BE (`rtw89`) answered the router in 17-109 ms on 1 ping in 3, and
    the game's servers took 110 ms typical, then 3-6 ms and 45 ms with power saving off. Ubuntu turns it on by
    default (`/etc/NetworkManager/conf.d/default-wifi-powersave-on.conf`). To turn it off, now and for every network:
    ```
    sudo apt install iw
    ```
    ```
    printf '[connection]\nwifi.powersave = 2\n' | sudo tee /etc/NetworkManager/conf.d/wifi-powersave-off.conf
    ```
    ```
    sudo iw dev $(nmcli -t -f DEVICE,TYPE dev | awk -F: '$2=="wifi"{print $1; exit}') set power_save off
    ```
    The `iw` line applies it now without dropping the connection; the file keeps it for every reconnect. A Realtek
    card on `rtw89` also needs its driver's own power saving off, from the next reboot:
    ```
    printf 'options rtw89_core disable_ps_mode=y\noptions rtw89_pci disable_aspm_l1=y disable_aspm_l1ss=y\n' | sudo tee /etc/modprobe.d/rtw89-no-powersave.conf
    ```
    Intel cards (`iwlwifi`, HOME-1, the Wi-Fi fallback on richard-linux-6) already have the driver's own power saving
    off (`power_save=N`); only the NetworkManager file and the `iw` line are needed. A weak signal adds jitter too:
    -67 dBm or better is good, so move the PC or router closer if it reads worse.
  - **Check it** (read-only; it changes nothing):
    ```
    linux/latency_check.sh
    ```
    Good: Wi-Fi power saving off, power profile performance, router avg under 5 ms with none over 15, AWS Oregon about
    35-45 ms without a VPN. It also times each display's VPN tunnel. On every PC that's the slow part: residential
    exits came out at 180-210 ms typical on 2026-11-29, with spikes of 1-2 s and some lost packets. `linux/vpn_netns.sh`
    picks the best of 3 exits (100 ms is the goal it rarely meets). The script times a neutral AWS server, never
    the game's own servers, so this PC's real address is never paired with the accounts' VPN exits there.
- Passwordless sudo for this user. The sandbox and VPN scripts run `sudo -n`.
- Packages:
  ```
  sudo apt install git xwayland x11-utils bubblewrap passt winetricks python3.12-venv python3.12-dev build-essential iw xdotool
  ```
  (`xdotool`: focusing, clicking and typing into a display's windows from a shell. linux-B lacked it on 2026-11-29.)
- Wine 11 (`winehq-stable`, installed to `/opt/wine-stable`) and Google Chrome (`/usr/bin/google-chrome`).
- Mesa 25.2.8 from Ubuntu 24.04's updates (`libgl1-mesa-dri`, `mesa-vulkan-drivers`; `sudo apt upgrade`). The game draws
  through Vulkan (DXVK, step 3.3).
- `mystvpn`, the Mysterium Linux CLI package. Only the scrapers use it; the buyer doesn't.

## 2. The code

```
git clone https://github.com/xthddrt/MapleMarket ~/MapleMarket && cd ~/MapleMarket
python3.12 -m venv .venv && .venv/bin/pip install -r requirements-linux.txt
ln -sf ~/MapleMarket/linux/nexon-launcher ~/.local/bin/nexon-launcher
```

Optional: clone `client-server` to `~/client-server` too. With it, the sandbox records the full traffic.

## 3. The game (once per Wine prefix)

**Every display's prefix is built from nothing by `linux/new_display.sh`, never copied from another display's**
(owner, 2026-12-02: "each new sandbox and wayland display should have a full completely walled off and separate everything.
so there is never any overlap"). It does steps 1-3 below by itself, installs the launcher inside the display's sandbox and lets
it update itself through the display's VPN. On a new PC, for the first display (`:5`, in `~/MapleMarket`): fill in step 4's
`config.local.json` and sign in step 5's VPN first, then:
```
linux/new_display.sh 5 --checkout ~/MapleMarket
```
The steps, for reference (and for a prefix that needs one of them again). Steps 2 and 3 change the prefix. Run them with the
launcher and the game closed and the display's sandbox stopped (`DISPLAY=:5 linux/sandbox.sh --stop`): a second wineserver on
the prefix breaks it, and the sandbox's own wineserver writes over the changes when it exits.

1. Install the Nexon launcher and MapleStory into a prefix of their own, `~/.wine-nexon` (`wineboot -i`, then
   `NexonLauncherSetup.exe` inside the display's sandbox; the game from the launcher, after the owner's sign-in).
2. Install the real fonts:
   ```
   WINEPREFIX=~/.wine-nexon winetricks -q corefonts tahoma
   ```
   Add no font substitutions for `Dotum` or `Gulim` (the game asks for both). The working PCs have Ubuntu's
   `fonts-noto-cjk` and no substitutions.
3. **DXVK 2.3** for the game, and **no Direct3D at all for the launcher**:
   ```
   WINEPREFIX=~/.wine-nexon winetricks -q dxvk2030
   ```
   ```
   for d in d3d9 d3d10core d3d11 dxgi; do WINEPREFIX=~/.wine-nexon wine reg add 'HKCU\Software\Wine\AppDefaults\nexon_client.exe\DllOverrides' /v "*$d" /d '' /f; done
   ```
   - `dxvk2030`, not `dxvk`. `dxvk` installs the newest DXVK (3.2 on 2026-11-26), and with it the game never reached
     its login screen. `dxvk2030` also installs `d3dx9`, `d3dcompiler_43` and `d3dcompiler_47`.
   - Without DXVK the game draws through Wine's own Direct3D 11, and its text overlaps: the Options window shows two
     tabs' rows at once, and the login's password box is drawn over.
   - The empty values switch those four DLLs off for the launcher (`nexon_client.exe`). On DXVK its page stays white.
   - Check, with the game running. This prints `0`:
     ```
     grep -c wined3d /proc/$(pgrep -x MapleStory.exe | head -1)/maps
     ```
   The same as the working PC (Intel UHD, Tiger Lake) and checked on an Intel HD 530 (Skylake), 2026-11-27.
4. In `winecfg`, under Graphics, turn **"Emulate a virtual desktop" off**.
5. In the game: **1366 x 768 windowed**. Keys: M for the minimap, Shift to jump, the arrows, and Esc > Change Channel. Same as the other PCs.

## 4. `config.local.json`

```
cp linux/config.local.example.json config.local.json
```

| Key | Scraper | Buyer |
|---|---|---|
| `machine` | a new name, e.g. `linux5` (never `desk1`, `desk2` or `mac`) | the same rule |
| `token` | **owner**: "The token" below | the same |
| `wine_prefix` / `launcher_command` | `~/.wine-nexon` / `~/.local/bin/nexon-launcher` | the same |
| `google_account` | this display's account | its own account |
| `minimap_pinned` | `true` | `true` |
| `scrape_only` | `true` | `false` |
| `money_account`, `buy_live` | — | `true` |
| `vpn_netns` | (leave unset: VPN on) | `false` |
| `max_displays` (main checkout only) | how many displays this PC may have: `2` on the Minis and WORK (the default), `4` on the HOME PCs | the same |

### The token (owner)

Every scraper and the central server share one token (the server's `INGEST_TOKEN`). It isn't in git. The example
file's `"<the owner's server token: ...>"` is only a placeholder: with it the server answers `401 Unauthorized` to
uploads, buy orders and the bootstrap alike. Copy the real one from one of these:

- **The server, in a browser:** sign in to the AWS account, open the instance's terminal at
  https://lightsail.aws.amazon.com/ls/remote/ca-central-1/instances/maple-market/terminal?protocol=ssh (or
  https://lightsail.aws.amazon.com/ls/webapp/ca-central-1/instances/maple-market/connect > **Connect using SSH**), and
  run there:
  ```
  sudo grep '^INGEST_TOKEN=' /srv/market/env
  ```
  The token is the part after `=`. (This only works on the server: `/srv/market` doesn't exist on the new PC.)
- **The server, by SSH** from a PC with the deploy key (`deploy/push_server.py`'s):
  ```
  ssh -i ~/.ssh/maple-lightsail.pem ubuntu@maplestory-market.com "sudo grep '^INGEST_TOKEN=' /srv/market/env"
  ```
- **Any working scraper:** the `"token"` value in its `~/MapleMarket/config.local.json`.

Paste it into this PC's file as the `"token"` value, replacing the whole placeholder between the quotes (keep the
quotes and the comma), and save:
```
gnome-text-editor ~/MapleMarket/config.local.json
```
```
"token": "<the token>",
```
Never paste it into a chat, a commit or a message to another session.

Check it, before the bootstrap. This prints the machine names the server knows and whether this PC's name is free,
never the token (once this PC has uploaded, its own name is listed too and shows as taken):
```
.venv/bin/python -c "import json, sync_client as sc; c = json.load(open('config.local.json')); n = [u['machine'] for u in sc.get(c, '/api/status')['uploads']]; print('token ok; machines:', n); print(repr(c['machine']), 'is TAKEN: pick another name' if c['machine'] in n else 'is free')"
```
`HTTP Error 401: Unauthorized` means the token is wrong (the placeholder, or part of it). A taken name must be changed
now: the bootstrap refuses it, and a second PC under one name would overwrite the first one's rows.

Then load the database from the server:

```
.venv/bin/python sync_client.py --bootstrap
```

It ends with `bootstrap: .../market.db ready for machine '<name>'` (about 7,600 `game_items` rows on 2026-11-27).
Without it every run ends with `no such table: crawls`.

## 5. Sign-ins (owner, once per display)

1. **VPN** (scrapers only):
   ```
   sudo linux/vpn_netns.sh up 5
   ```
   ```
   sudo linux/vpn_netns.sh auth 5
   ```
   The owner approves the link `auth` prints. Then:
   ```
   sudo linux/vpn_netns.sh connect 5 CA <city>
   ```
2. **The display's Chrome:** start the display, then open its Chrome and sign in to `google_account` there. Never copy a signed-in profile into that folder; Google signs the copy out.
   ```
   linux/own_display.sh true
   ```
   ```
   DISPLAY=:5 google-chrome --ozone-platform=x11 --user-data-dir="$HOME/.config/google-chrome-maple" --profile-directory="Profile 2" https://accounts.google.com
   ```

## 6. Check, then run

```
linux/setup_own_display.sh
```

It fixes what it can and lists every TODO. Run it until none are left. (It still checks the first PC's own values: on
any other PC, `config.local.json: google_account, machine` and "sign this Chrome in to <the first PC's account>" are
expected when this PC has its own name and account, signed in in step 5.)

Every runner starts through a keeper, in a systemd scope of its own. An out-of-memory kill takes down the whole scope.

**Scraper:**

```
systemd-run --user --scope -q --unit=mm5-keeper-$(date +%H%M%S) bash -c 'cd ~/MapleMarket && MM_DISPLAY=:5 setsid nohup linux/keep_runner.sh 24 >/dev/null 2>&1 </dev/null & disown'
```

**Buyer:** the same command with `MM_RUNNER_ARGS=--orders-only` added before `linux/keep_runner.sh`.

**Item data:** a new display's `market.db` starts empty. Its runner builds the `game_items` table by itself at its first
pass, from the display's own game (once MapleStory is installed; `shop_reader.require_game_data`, about 5 s; since
2026-12-03, when mini-4 :8 stopped every pass at "No game item data" until it was built by hand). By hand, the same:

```
.venv/bin/python build_game_items.py
```

What the keeper and `linux/own_display.sh` handle by themselves, both seen on an Intel HD 530 (Skylake) on 2026-11-27:

- **A GPU hang that leaves the display black.** The kernel logs `Xwayland[<pid>] context reset due to GPU hang`
  (rcs0 preemption time out). Most hangs pass and the display keeps drawing. Once in a while the display then stays
  black for good. The game, launcher and Chrome are still there but show nothing, and the runner fails at every step
  without stopping (5 h on linux-B). The keeper restarts the runner, the sandbox and the display's Xwayland when its
  Xwayland had a hang and the whole display is black on two screenshots 10 s apart. Each restart means a new Google
  sign-in, and Google may ask the owner to verify. The kernel resets the GPU when the display's drawing doesn't yield
  within the render engine's preemption timeout (`Resetting rcs0 for preemption time out`), so step 1 raises it to 5 s
  (linux-B, 2026-11-28: 6 hangs in a day at 640 ms). Check by hand:
  ```
  journalctl -k -b | grep 'GPU hang'
  ```
- **A slow first launcher.** After the sandbox starts, the launcher's page stayed white for over 3 minutes, its CPU
  idle: 2 min 16 s went before its first HTTPS connection. No proxy is set in the prefix, which Chromium under Wine
  takes as "detect it" (WPAD); `linux/nexon-launcher` passes `--no-proxy-server`. `own_display.sh` also gives the
  launcher 180 s (`MM_LAUNCHER_WAIT_S`; the runner's own default is 30 s, after which it restarts everything and,
  after 5 tries, waits 30 min "for maintenance").
- **A launcher page white in patches after the sign-in.** Only PLAY, the news carousel and the game dock drew, and the
  rest stayed white for minutes. The runner's clicks on the white page then opened the news filter instead, and its first
  PLAY missed. `linux/nexon-launcher` passes `--ui-disable-partial-swap` on a game display, so every frame repaints the
  whole window; with it, the page drew fully the moment it opened (linux-B, 2026-11-27 21:39).
- **A new VPN exit.** When the VPN's exit IP changes, the runner opens the launcher, takes Google's sign-in as far as it
  can, and waits for the owner (`ALERT new_vpn_exit`): sign in on the display (Google, and any check it asks for).

Watch progress in `logs/crawl_*.log` and `logs/keep_runner_<N>.log`. Uploads are in `logs/sync.log`: a
`sync: N rows, ...` line each minute; `sync failed (HTTPError: HTTP Error 401: Unauthorized)` means the token is wrong. To stop: `touch stop_after_pass.txt`, or right away with:

```
.venv/bin/python tools/stop_runner.py
```

## More displays on the same PC (`:6` to `:9`)

**How many:** at most 2 displays on each Mini and on WORK, at most 4 on each HOME PC (owner, 2026-12-02: "all mini-pcs and
work-pc can have at most 2 full sandbox displays. and home- can have atmost 4. so anything that is not used needs to be deleted for
storage purposes. so building a new one if you are at limit inform owner and they can decide what to delete"). The HOME PCs set
`"max_displays": 4` in `~/MapleMarket/config.local.json`; without it the limit is 2. `linux/new_display.sh` builds no new display
at the limit: it lists the PC's displays and what isn't used, and stops. The owner then says which one to delete:
```
python3 linux/display_walls.py space
```
lists each display's prefix with its size and last use, and everything nothing uses (prefixes and Chrome folders set aside by a
rebuild, retired ones). Deleting is the owner's call, one display at a time (it refuses a running one; without `--yes` it only
lists what would go and the space it frees):
```
linux/remove_display.sh N [--checkout DIR] --yes
```
```
linux/remove_display.sh N --set-asides --yes
```
The first deletes a whole display (prefix, Chrome folder, sandbox state with its accounts' identities, VPN namespace, and its
checkout unless it is the main one); the second only what a rebuild of `:N` set aside, once the rebuilt display runs.

Each display has its own checkout, Wine prefix, Chrome folder, sandbox identity, VPN tunnel, Google account and
`machine` name, **all made from nothing**: nothing is copied from another display, ever (owner, 2026-12-02: "each new sandbox
and wayland display should have a full completely walled off and separate everything. so there is never any overlap. so no
more copying any from anything in one to another"). Each display uses about 4 GB of RAM, and its prefix about 3 GB once the
game is in.

Until 2026-12-02 this section copied the PC's prefix (`cp -a`) and deleted the old account's traces by hand. A copy keeps what the game, its anti-cheat, the launcher and Wine make once per install and never change:
`C:\ProgramData\mntemp` (16 random bytes from the game's first start), the anti-cheat's service and its logs, the launcher's
encryption key, Wine's graphics and sound ids, the overlay's profile, the web cache, and, when the marks weren't deleted, the
previous account's device stamp (`maple_hf2`, which names the account number it was issued to and goes back to Nexon on the next
connection). To the game, every display copied from one prefix was one install: HOME-1's three displays all had one `mntemp`, and
the three accounts blocked from 2026-11-30 to 12-02 were made on copies of one played prefix. `linux/display_walls.py` finds these
values in every prefix of a PC.

1. **VPN tunnel `mmN`** (the owner): `sudo linux/vpn_netns.sh up N`, then sign its Mysterium in: the owner approves
   `sudo linux/vpn_netns.sh auth N` in a browser, or, when a display is retired, its sign-in moves over:
   `sudo linux/vpn_netns.sh down OLD`, then `sudo mv /root/mystvpn-mmOLD/mystvpn /root/mystvpn-mmN/`. Move it, never
   copy it: one sign-in in two tunnels at once breaks both. Leave `exit-history` behind, so the new account doesn't
   prefer the old one's IPs. The sandbox's start connects the exit (the fastest of 3, packet loss counted).
   A buyer has no tunnel: set `"vpn_netns": false` in its config after step 2 (the builder stops before the launcher and says so).
2. **Build it** (about 15 minutes; `--dry-run` shows the steps first):
   ```
   linux/new_display.sh N --machine <pc>-N --account <its google account>
   ```
   It makes the checkout `~/MapleMarket-N` (a worktree of main on the branch `display-N`, the main checkout's `.venv`
   linked), its `config.local.json` (mode 600: the server, the token and the PC's settings from the main checkout's
   config; never another display's account, machine name, prefix or roles), and the prefix `~/.wine-nexon-N`: `wineboot`,
   the fonts, DXVK 2.3 and the launcher's no-Direct3D overrides (step 3), then Nexon's installer and the launcher's own update
   inside the display's sandbox, through its VPN. The installer is Nexon's public `NexonLauncherSetup.exe`, kept in
   `~/.cache/maple-market` (the same file for everyone). At the end the prefix is recorded as built fresh
   (`~/.config/maple-sandbox-N/prefix-birth.json`). Stopped half way (no VPN sign-in yet, a slow download): run it again; it
   goes on from where it stopped. A buyer's keys (step 4's table) are set by hand in the new config afterwards.
3. **Chrome folder:** `~/.config/google-chrome-maple-N`, made empty by the display's first start. The owner signs it in
   during the launcher's first Google sign-in. Never copy a signed-in profile there, or any other display's Chrome folder.
4. **Check:** `MM_DISPLAY=:N linux/setup_own_display.sh` lists what's left, and `python3 linux/display_walls.py` prints
   every prefix of the PC and anything two of them share (`nothing shared`, or what to rebuild).
5. **First start, the owner signing in, then the game installed from the launcher:**
   ```
   cd ~/MapleMarket-N && MM_DISPLAY=:N systemd-run --user --scope --quiet --unit=mm-launcher-N linux/own_display.sh linux/nexon-launcher
   ```
   A new Google login with no Nexon account gets Nexon's "Create Your New Account" pages: country, date of birth, a
   name of 2-64 characters, the terms. Those are the owner's to fill in. The launcher then offers MapleStory to install
   (about 2 GB, through the VPN): install it from there. A new account then goes to the FM with `new-to-fm/` (its README),
   and the runner starts through the keeper with `MM_DISPLAY=:N`.

### Rebuilding a display made before 2026-12-02

Every display set up before `linux/new_display.sh` (HOME-1's, HOME-2's, the Minis') has a copied prefix, or is the prefix
the others were copied from: rebuild each one, one display at a time (owner, 2026-12-02: "this should apply to existing 3
account one pc like home1 and home2 as well"). Until it is rebuilt, the display still starts, and its sandbox log and
`linux/sandbox_audit.py :N` (`walls`) say it isn't walled off. Once rebuilt, its sandbox refuses to start if its prefix ever
shares an install value with another prefix (a copy).

1. Stop the display's runner (in its checkout: `touch stop_after_pass.txt`, or `.venv/bin/python tools/stop_runner.py`), then
   `DISPLAY=:N linux/sandbox.sh --stop`.
2. Rebuild it, naming its checkout when that isn't `~/MapleMarket-N` (on HOME-1, `:6` runs from `~/MapleMarket-2`):
   ```
   linux/new_display.sh N --rebuild --checkout ~/MapleMarket-<its checkout>
   ```
   The old prefix is set aside next to the new one, `~/.wine-nexon-N.set-aside-<date>`, kept (delete it by hand once the
   new one runs). What stays the display's: its checkout and config, its account and that account's identity (the same
   device to Google and Nexon), its Chrome sign-in (unless the Chrome folder is a copy of another display's: then it is set aside
   too and the owner signs the new one in), and the account's own game marks, put back at the next start without any value
   another account on this PC has too (`linux/sandbox_identity.py`, `switch_markers`).
3. The launcher's first start, signed in (the runner's own sign-in does it when the display's Chrome is still signed in),
   and MapleStory installed from the launcher (step 5 above). Then the runner, through the keeper, as before.
4. `python3 linux/display_walls.py` once every display of the PC is rebuilt: `nothing shared`. A line `LINKED ... the same
   maple_ur` between two accounts whose prefixes were both built fresh means the game made that value from the PC itself (its
   hardware), not from a copy: tell the owner.

What to expect, and what isn't normal:

- **Timings on a good exit:** the launcher's window appears within ~10 s and its page within ~1 min. Google's pages
  answer within a few seconds. Much slower means the tunnel:
  - run `sudo linux/tunnel_check.sh` (read-only: loss on the path to Mysterium's gateway, through the tunnel, lost DNS
    queries, Google's response times);
  - and reconnect: stop the sandbox (`DISPLAY=:N linux/sandbox.sh --stop`), then `sudo linux/vpn_netns.sh down N`,
    `up N`, `connect N`.
  On 2026-11-29 every PC's tunnels lost 10-37% of pings, mostly before the exit, at Mysterium's gateways.
- **DNS through the tunnel** (749ff30, automatic): the sandbox's resolver retries after 1 s, 4 times
  (`options timeout:1 attempts:4`). The namespace asks 1.1.1.1 and 8.8.8.8 (`timeout:1 attempts:3 rotate`). With
  glibc's default 5 s, every lost query stalled pages 5-15 s and the launcher showed "Error 404" / "Something went
  terribly wrong". A tunnel set up before 749ff30 keeps its old `/etc/netns/mmN/resolv.conf` until its next `up`.
- **Keyboard focus:** a display has no window manager, so clicking a window doesn't give it the keyboard. On `:6` the
  owner's typing went to Chrome while the launcher's country box was clicked. Give it by hand:
  `DISPLAY=:N xdotool windowfocus <window id>` (ids: `DISPLAY=:N xwininfo -root -tree`).
- **A launcher stuck on an empty list or a white page:** reload it with Ctrl+R (focus it first), or restart it with the
  start command above. Its page comes from `nxl.nxfs.nexon.com` through the tunnel.

