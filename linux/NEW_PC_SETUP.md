# New Linux PC: from nothing to running scrapers

A PC runs one or more **game displays**. Each display is a window on the desktop (`Xwayland on :N`) with its own MapleStory
account, its own Wine install of the game, its own Chrome, its own residential VPN and its own copy of this repo, and a runner
scraping the Free Market through it. Displays are **walled off** from each other: nothing one display writes is shared with or
visible to another (part 7).

Do the parts in order. Part 1-3 are once per PC; part 4 is once per display; parts 5-8 are for later.

| Part | What | Who | Time |
|---|---|---|---|
| 0 | What to have ready | owner | - |
| 1 | The PC: settings, network, packages | agent (sudo password: owner, once) | ~45 min |
| 2 | The code | agent | ~10 min |
| 3 | The PC's config and the server token | **owner** gives the token; agent checks it | ~5 min |
| 4 | Each display: VPN, build, sign-ins, game, FM, runner | agent, with the **owner** for the VPN approval and the sign-ins | ~30 min + ~20 min to the FM |
| 5 | Deleting a display | agent, on the **owner's** word | ~1 min |
| 6 | Walling off a display made before 2026-12-03: rebuilt from its own installer, a checkout of its own | agent, on the **owner's** word | ~15 min + ~1 min |
| 7 | What is walled off, and the checks | - | - |
| 8 | Troubleshooting | - | - |

**Owner** marks a step only the owner does: passwords, approvals, sign-ins, terms, account pages, which display to delete. An
agent never types a password or a verification code, never accepts terms for the owner and never solves a CAPTCHA.

## 0. Have these ready (owner)

- **The server token** (part 3): a way to read it, from the server or from a working scraper.
- **The PC's name** and **its limit**: each display has a machine name for the server, `<pc>-<N>` (`mini-4-8`: letters,
  digits, `-` and `_` only, never used before by any display), and a name on the server's PCs tab of the owner's choosing,
  `<pc>.<k>` (`mini-4.1`). The limit is 2 displays on each Mini and on WORK, 4 on each HOME PC.
- **For each display:** a Google account made for it alone (never one used anywhere else, never the owner's own), and the
  owner's phone for Google's checks. Nexon's account is made from that Google login on the display itself (part 4.4).
- **The VPN:** a Mysterium sign-in per display (the owner approves a link in a browser), or the sign-in of a display being
  deleted, which moves over (part 4.2).

## 1. The PC (once)

1. **Ubuntu with GNOME on Wayland.** Settings: Screen Blank **Never**, Automatic Suspend **Off**, Screen Lock **Off**.
2. **Power mode Performance** (it stays across reboots):
   ```bash
   powerprofilesctl set performance
   ```
3. **Passwordless sudo for this user** (owner: types the sudo password once to set it). The VPN and sandbox scripts call
   `sudo -n` and stop when sudo asks for a password:
   ```bash
   echo "$USER ALL=(ALL) NOPASSWD: ALL" | sudo tee /etc/sudoers.d/90-maple-$USER && sudo chmod 440 /etc/sudoers.d/90-maple-$USER && sudo visudo -c
   ```
   (`visudo -c` must print `parsed OK` for every file.)
4. **Packages:**
   ```bash
   sudo apt install git curl openssl xwayland x11-utils xdotool bubblewrap passt winetricks iw python3.12-venv python3.12-dev build-essential
   ```
   - **Wine 11** from WineHQ (`winehq-stable`, it installs to `/opt/wine-stable`).
   - **Google Chrome** (`/usr/bin/google-chrome`).
   - **Mesa** from Ubuntu 24.04's updates (`libgl1-mesa-dri`, `mesa-vulkan-drivers`); the game draws through Vulkan (DXVK):
     ```bash
     sudo apt upgrade
     ```
   - **`mystvpn`**, the Mysterium Linux CLI package (scrapers only).
5. **Intel graphics (i915):** a longer GPU preemption timeout (640 ms to 5 s; part 8, "A black display"). After part 2:
   ```bash
   sudo cp ~/MapleMarket/linux/i915-preempt-timeout.service /etc/systemd/system/ && sudo systemctl enable --now i915-preempt-timeout.service
   ```
   Check: `cat /sys/class/drm/card*/engine/rcs0/preempt_timeout_ms` prints `5000`.
6. **Network, for the lowest latency:**
   - **A wired Ethernet cable to the router** whenever possible (the router answers in ~1 ms, the game's servers in AWS Oregon in
     ~40 ms).
   - **On Wi-Fi, power saving off**, now and for every network (with it on, the card dozes between the game's packets:
     17-109 ms to the router on linux-home-2):
     ```bash
     printf '[connection]\nwifi.powersave = 2\n' | sudo tee /etc/NetworkManager/conf.d/wifi-powersave-off.conf
     ```
     ```bash
     sudo iw dev $(nmcli -t -f DEVICE,TYPE dev | awk -F: '$2=="wifi"{print $1; exit}') set power_save off
     ```
     A Realtek card on `rtw89` also needs its driver's own power saving off (from the next reboot). Intel cards (`iwlwifi`)
     have it off already:
     ```bash
     printf 'options rtw89_core disable_ps_mode=y\noptions rtw89_pci disable_aspm_l1=y disable_aspm_l1ss=y\n' | sudo tee /etc/modprobe.d/rtw89-no-powersave.conf
     ```
     A signal of -67 dBm or better; move the PC or the router closer if it reads worse.
   - **Check it** after part 2 (read-only): `linux/latency_check.sh`. Good: Wi-Fi power saving off, power profile
     performance, the router under 5 ms with none over 15, AWS Oregon 35-45 ms without a VPN. It times a neutral AWS server,
     never the game's own, so this PC's own address is never paired with the accounts' VPN exits.

## 2. The code (once)

```bash
git clone https://github.com/xthddrt/MapleMarket ~/MapleMarket && cd ~/MapleMarket
```
```bash
python3.12 -m venv .venv && .venv/bin/pip install -r requirements-linux.txt
```
```bash
mkdir -p ~/.local/bin && ln -sf ~/MapleMarket/linux/nexon-launcher ~/.local/bin/nexon-launcher
```

`~/MapleMarket` is **the PC's own checkout**: its code, its Python (`.venv`) and its config (part 3). It runs no display: each
display gets a checkout of its own, `~/MapleMarket-N`, made by part 4's builder. Optional: `client-server` cloned to
`~/client-server`, with which the sandbox records the full traffic.

Then part 1.5's GPU service and part 1.6's check.

## 3. The PC's config and the server token (once)

1. **The PC's config**, with only what every display on this PC has alike:
   ```bash
   cp linux/config.local.example.json config.local.json && chmod 600 config.local.json
   ```
   | Key | Value |
   |---|---|
   | `server`, `server_ip` | as in the example |
   | `token` | **owner**: step 2 |
   | `max_displays` | `2` on the Minis and WORK, `4` on the HOME PCs |
   | `interval_s`, `launcher_command`, `minimap_pinned`, `ocr_threads` | as in the example |

   No `machine`, `google_account` or `wine_prefix` here: those are each display's own (part 4).
2. **The token (owner).** Every scraper and the central server share one token (the server's `INGEST_TOKEN`). It isn't in git.
   Read it from one of these:
   - **The server, in a browser:** sign in to the AWS account, open the instance's terminal at
     https://lightsail.aws.amazon.com/ls/remote/ca-central-1/instances/maple-market/terminal?protocol=ssh (or
     https://lightsail.aws.amazon.com/ls/webapp/ca-central-1/instances/maple-market/connect > **Connect using SSH**), and run
     there `sudo grep '^INGEST_TOKEN=' /srv/market/env`. The token is the part after `=`.
   - **The server, by SSH** from a PC with the deploy key:
     ```bash
     ssh -i ~/.ssh/maple-lightsail.pem ubuntu@maplestory-market.com "sudo grep '^INGEST_TOKEN=' /srv/market/env"
     ```
   - **Any working scraper:** the `"token"` value of its `config.local.json`.

   Paste it as the `"token"` value, replacing the whole placeholder between the quotes, and save:
   ```bash
   gnome-text-editor ~/MapleMarket/config.local.json
   ```
   Never paste it into a chat, a commit or a message to another session.
3. **Check the token** (prints the names the server knows, never the token). `HTTP Error 401: Unauthorized` means it's wrong:
   ```bash
   cd ~/MapleMarket && .venv/bin/python -c "import json, sync_client as sc; c = json.load(open('config.local.json')); print('token ok; names on the server:', sorted(u['machine'] for u in sc.get(c, '/api/status')['uploads']))"
   ```

## 4. A display (once per display; the first is `:5`, then `:6`, `:7` ...)

Every display is built from nothing by `linux/new_display.sh`, in its own checkout `~/MapleMarket-N`, with its own Wine prefix
`~/.wine-nexon-N`, Chrome folder, sandbox identity, VPN tunnel `mmN` and its own download of Nexon's installer. Nothing is copied
from another display, ever.

### 4.1 Choose

- **N**: a display number not used on this PC, 5-19 (`python3 linux/display_walls.py` lists the ones in use).
- **Its machine name** (`--machine`): `<pc>-<N>` (`mini-4-8`), never used before by any display on any PC. Letters, digits, `-`
  and `_` only: the server refuses any other name, every upload `HTTP Error 400` (mini-4 :8 as `mini-4.1`, 2026-12-03). The
  builder asks the server and refuses a name it has data from (a new database numbers its rows from 1 again, and under an old
  name they would overwrite that one's).
- **Its name on the PCs tab** (owner): `<pc>.<k>` (`mini-4.1`), one line in `central_server.py`'s `PC_NAMES`
  (`"mini-4-8": "mini-4.1"`), on the server once `deploy/push_server.py` has run from a PC with the Lightsail key. A display it
  replaces goes into `PCS_RETIRED`, off the tab (its rows stay).
- **Its account** (`--account`): the Google account made for it (part 0).
- **Scraper or buyer.** A buyer has no VPN (it buys from the home line): after 4.3 stops at the VPN, set `"vpn_netns": false`,
  `"scrape_only": false`, `"money_account": true` and `"buy_live": true` in `~/MapleMarket-N/config.local.json`, then run 4.3 again.

### 4.2 Its VPN (scrapers)

```bash
sudo ~/MapleMarket/linux/vpn_netns.sh up N
```
Then the sign-in, one of:
- **A new sign-in (owner):** run this and approve the link it prints, in a browser:
  ```bash
  sudo ~/MapleMarket/linux/vpn_netns.sh auth N
  ```
- **A deleted display's sign-in:** when 4.3 deletes a display on the owner's word, its sign-in moves to `mmN` by itself. By hand
  (the old display deleted first): `sudo ~/MapleMarket/linux/vpn_netns.sh take N OLD`. Its exit history stays behind, so the new
  account keeps none of the old one's IPs. One sign-in is never in two tunnels at once: that breaks both.

The tunnel connects by itself (the fastest of 3 Canadian exits) when the build and the sandbox need it.

### 4.3 Build it

A dry run first (it changes nothing), then for real:
```bash
cd ~/MapleMarket && linux/new_display.sh N --machine <pc>-<N> --account <google account> --dry-run
```
```bash
cd ~/MapleMarket && linux/new_display.sh N --machine <pc>-<N> --account <google account>
```

**It asks about every other display on this PC first** (owner, 2026-12-03: "it should always prompt you to ask if you want to
delete the old ones fully"). For each one it shows the account, name, checkout, size, last use, and whether it is running, and
asks: delete it fully, or keep it. Either way the new display is walled off from it. Deleting is for good: its Wine prefix,
Chrome folder, identity and game marks, checkout (logs, captures, database) and VPN tunnel (part 5).
- At a terminal, it asks the owner one display at a time, then once more ("type yes").
- Run by an agent, it stops (exit 6) with the list: the agent asks the owner, then runs it again with the answer,
  `--keep-others` (none deleted) or `--delete-others 6,7` (those deleted, the rest kept). A running display is never deleted:
  stop it first (part 8, "Stopping a display").
- At the PC's limit after that, it stops (exit 5): the owner picks one to delete.

Then, about 10-15 minutes:
1. its name checked with the server, its checkout `~/MapleMarket-N` (a worktree of main, branch `display-N`, the PC's `.venv`
   linked) and its own `config.local.json` (mode 600: the PC config's keys, then its own name, account and prefix);
2. Nexon's installer, its own download through `mmN`, checked (a Windows NSIS installer signed by NEXON Korea Corporation;
   `linux/nexon_installer.py`);
3. its X server `:N`; a new Wine prefix (`wineboot`); the fonts and DXVK 2.3 (`winetricks corefonts tahoma dxvk2030`) and no
   Direct3D for the launcher;
4. the launcher installed inside the display's sandbox, then its own update from Nexon (~250 MB), through `mmN`;
5. the prefix recorded as built fresh (from then on its sandbox refuses to start if it ever shares an install value with another
   prefix), the installer deleted, and the display's database loaded from the server (`sync_client.py --bootstrap`).

Stopped half way (exit 4: no VPN sign-in yet, a slow download): fix what it says, run it again; each step done is skipped.

### 4.4 First start and the owner's sign-ins

```bash
cd ~/MapleMarket-N && MM_DISPLAY=:N systemd-run --user --scope --quiet --unit=mmN-launcher-$(date +%H%M%S) linux/own_display.sh linux/nexon-launcher
```
The window `Xwayland on :N` opens with the launcher's login page. **The owner**, in that window:
1. **Continue with Google** in the launcher. The display's Chrome opens: its first-run terms (accept or not: the owner's call),
   then the sign-in with the display's account, and any check Google asks for (phone).
2. **Nexon's "Create Your New Account"** pages in the launcher: country (Canada, from the VPN), date of birth, a name of 2-64
   characters, the terms, the picture check. Then the launcher is signed in (its account name top right).

Sign in with the account given to `--account`. Another one: the display's config and its identity folder must be renamed to it
before the runner starts (ask the agent).

A display has no window manager: a click doesn't give a window the keyboard. When typing goes to the wrong window:
`DISPLAY=:N xdotool windowfocus <window id>` (ids: `DISPLAY=:N xwininfo -root -tree`).

### 4.5 The game

In the launcher: **MapleStory**, **Classic World**, **Install** (~1.1 GB through the VPN). It shows **PLAY** when done.

### 4.6 A new account to the Free Market

A new account has no character. `new-to-fm/README.md` takes it from character select to the FM by itself (~20 min): PLAY in the
launcher; the game logs in from the launcher's sign-in (nothing typed): **Login**, world **Windia**, channel **18**; then at
character select:
```bash
cd ~/MapleMarket-N && DISPLAY=:N MM_NESTED=1 systemd-run --user --scope -p MemoryMax=2G .venv/bin/python new-to-fm/new_to_fm.py NAME1,NAME2,NAME3 --slot 1
```
It ends with `IN THE FREE MARKET`; a stage that stops says how to go on (`--from <stage>`).

### 4.7 Check, then the runner

```bash
cd ~/MapleMarket-N && MM_DISPLAY=:N linux/setup_own_display.sh
```
Every line `ok`, or a `TODO` with what does it. When it prints `ready`, the runner through its keeper (a systemd scope of its
own; the keeper restarts the runner when it stops, stalls or the display goes black):
```bash
systemd-run --user --scope -q --unit=mmN-keeper-$(date +%H%M%S) bash -c 'cd ~/MapleMarket-N && MM_DISPLAY=:N setsid nohup linux/keep_runner.sh 24 >/dev/null 2>&1 </dev/null & disown'
```
A buyer: the same with `MM_RUNNER_ARGS=--orders-only` before `linux/keep_runner.sh`. The runner builds the display's item table
from its own game at its first pass (~5 s).

### 4.8 Watch it

In `~/MapleMarket-N/logs/`: `crawl_*.log` (each room read), `keep_runner_N.log` (restarts), `sync.log` (a `sync: N rows` line
each minute; `HTTP Error 401` means the token is wrong, `HTTP Error 400` a machine name the server refuses: 4.1). The display
appears on the server's PCs tab with its first rows, under its `PC_NAMES` name once the server has it (else its machine name).
Then `python3 ~/MapleMarket/linux/display_walls.py` once more: `nothing shared`.

## 5. Deleting a display (owner's word)

Only on the owner's word, one display at a time. Building a new display asks this by itself (4.3). By hand, a list first:
```bash
cd ~/MapleMarket && linux/remove_display.sh N
```
```bash
cd ~/MapleMarket && linux/remove_display.sh N --yes
```
It refuses a running display, and a `--checkout` that is another display's (without one it takes the checkout whose config names
`:N`'s prefix, not one found by its number). It deletes its Wine prefix (and anything set aside from it), its Chrome folder, its
sandbox state (the accounts' identities and game marks), its X server window, its VPN namespace, and its checkout `~/MapleMarket-N`
with its logs, captures and database; the PC's own checkout stays. Its Mysterium sign-in stays in `/root/mystvpn-mmN` for a new display
(4.2). `python3 linux/display_walls.py space` lists every display against the limit and what nothing uses (sizes, last use).
What a rebuild set aside, once the rebuilt display runs: `linux/remove_display.sh N --set-asides --yes`.

## 6. Walling off a display made before 2026-12-03

Two steps, each on the owner's word, one display at a time, with the display stopped (part 8, "Stopping a display").
`python3 linux/display_walls.py` says which a PC still needs.

### 6.1 Rebuilt from nothing, from its own installer

Until 2026-12-02 displays were made by copying a Wine prefix (`cp -a`), and a copy carries what the game, its anti-cheat, the
launcher and Wine make once per install (`C:\ProgramData\mntemp`, the anti-cheat's service and logs, the launcher's key, Wine's
graphics and sound ids, the overlay's profile, the previous account's device stamp). To the game, every display copied from one
prefix was one install: HOME-1's three displays shared one `mntemp`, and the three accounts blocked from 2026-11-30 to 12-02 were
made on copies of one played prefix. Such a display still starts, and the report says `NOT built fresh`. Displays rebuilt on
2026-12-02 were installed from one PC-wide installer (`~/.cache/maple-market/NexonLauncherSetup.exe`); since 2026-12-03 each
display downloads its own (two downloads differed in their bytes), and its birth record keeps that file's sha256. The report says
`note :N was built from no installer of its own on record` for those, and `SHARED ... one installer file` for two installed from
one file. Rebuild each such display:

1. A dry run, then the rebuild:
   ```bash
   cd ~/MapleMarket && linux/new_display.sh N --rebuild --dry-run
   ```
   ```bash
   cd ~/MapleMarket && linux/new_display.sh N --rebuild
   ```
   Its checkout is the one whose config names its prefix (`python3 linux/display_walls.py checkout N`), never found by its number
   (HOME-2's `~/MapleMarket-5` is `:9`'s). `--checkout DIR` only when that prints nothing; the builder refuses another display's.
   The old prefix is set aside next to the new one (`~/.wine-nexon-N.set-aside-<date>`), kept until the owner has it deleted
   (part 5; each set-aside is 2-6 GB: look at the free space first). What stays the display's: its checkout and config, its account
   and that account's identity, its Chrome sign-in (unless its Chrome folder is a copy of another display's: then it is set aside
   too and the owner signs the new one in), and the account's own game marks, without any value another account here has too.
2. Its first start and the game, as 4.4-4.5 (the runner's own sign-in does it while the Chrome is still signed in); then the
   runner, as 4.7.
3. Once every display of the PC is rebuilt: `python3 linux/display_walls.py` prints `nothing shared`, and the old PC-wide
   installer can go (the owner's word): `rm ~/.cache/maple-market/NexonLauncherSetup.exe`. A line `LINKED ... the same maple_ur`
   between two accounts whose prefixes were both built fresh means the game made it from the PC's own hardware, not a copy: tell
   the owner (on mini-4, a fresh prefix's `maple_ur` differed from the blocked z561's on the same PC, 2026-12-03).

### 6.2 A checkout of its own, `~/MapleMarket-N`

A display made before 2026-12-03 may run in the PC's own checkout `~/MapleMarket` (`:5` on most PCs: the report's `note ... is a
display's checkout and the PC's own`), or in a checkout named after another number (HOME-1's `:6` in `~/MapleMarket-2`). Each
goes to `~/MapleMarket-N`:
```bash
cd ~/MapleMarket && linux/move_display.sh N --dry-run
```
```bash
cd ~/MapleMarket && linux/move_display.sh N
```
- **From the PC's checkout**, the display's config keys (machine name, account, prefix, buyer keys, with the server and token)
  go into a config of its own, and its data moves with it (`market.db` and the other databases, `logs/`, `captures/`, upload
  state, stop files): a rename, nothing copied. The PC's config keeps the PC's keys only (server, token, `max_displays`, ...);
  the whole old config is kept in `~/.config/maple-sandbox-N/config-before-move-<time>.json`. The PC's local edits (learned
  portal spots) are listed, not moved.
- **From a checkout named after another number**, the checkout is renamed (`git worktree move`), everything in it along.
- Where `~/MapleMarket-N` is another display's (HOME-2's `~/MapleMarket-5` is `:9`'s), move that one first:
  `linux/move_display.sh 9`, then `linux/move_display.sh 5`.

The machine name stays, so its uploads go on under it. It refuses a running display, and any program working in what moves or
holding a file of it open (another display's buyer reading its database: it lists them). The display's own timers that run
from there (made with `systemd-run`: `mm-buyer-report-N`) are stopped first and made again from `~/MapleMarket-N` after, the
same schedule; one from a unit file stops the move. Another checkout's config path into what moved (a buyer's `crawl_db`) is
made to name the new place, each change shown. Then its runner starts from `~/MapleMarket-N` (4.7), and the report has no
`note ... the PC's own` line.

## 7. What is walled off

**Each display's own, written by it, seen by no other:** its checkout `~/MapleMarket-N` (its `config.local.json` with its name
and account, logs, captures, `market.db`), its Wine prefix `~/.wine-nexon-N` (the game, the launcher, everything they write), its
Chrome folder `~/.config/google-chrome-maple-N` (`:5`: no `-5`), its sandbox state `~/.config/maple-sandbox-N` (each account's
identity: machine id, MAC, host name, board, Windows ids; each account's game marks), its VPN namespace `mmN` with its own
Mysterium sign-in and exit history, its X server `:N`, its systemd scopes `mmN-*`, and its own download of Nexon's installer
(deleted once installed: every download is stamped, the same size and signer but its own sha256: HOME-1's and HOME-2's seven,
2026-12-03).

**Inside its sandbox** (`linux/sandbox.sh`), the game, the launcher and Chrome see none of the home folder but their own prefix
and Chrome folder, their own nxl:// handler file (written for the display: the PC's can name another display's prefix), their
own `/tmp` with only their own X socket, no `/run/user` (no D-Bus, keyring or agents), their own
network (pasta, inside the display's VPN), their own identity, and the real CPU and GPU.

**Read by every display alike, written by none:** the system's programs (Ubuntu, Wine, Chrome, Mesa), the PC's checkout
`~/MapleMarket` (this repo's code and `.venv`, and the PC config: server, token, limit), `~/.local/bin/nexon-launcher`, and the
public files winetricks and Wine install from `~/.cache/winetricks` and `~/.cache/wine` (Microsoft's fonts, DXVK, Wine Mono:
checked against their published checksums, the same bytes for anyone anywhere).

**The checks:**
- `python3 linux/display_walls.py`: every prefix, Chrome folder, account and checkout config on this PC, and anything two of them
  share: the same install value in two prefixes or Chrome folders (a copy), the same game mark or identity value for two accounts,
  two displays installed from one installer file, a config path into another display's checkout, one config linked into two
  checkouts, one name, account or prefix in two configs. `nothing shared`, or what to fix. Shown as notes, allowed by the owner
  (2026-12-03), not counted: two displays on one VPN exit, and a buyer's `crawl_db` reading a scraper's database on the same PC
  (read-only). `python3 linux/display_walls.py checkout N`: display
  `:N`'s checkout (the one whose config names its prefix).
- `python3 linux/display_walls.py check N PREFIX`: run by the sandbox before each start; a display built fresh that shares an
  install value since doesn't start.
- `MM_DISPLAY=:N linux/setup_own_display.sh`: one display, everything (4.7).

## 8. Troubleshooting

- **Stopping a display.** Its runner (in its checkout: `touch stop_after_pass.txt` to stop after the pass, or at once
  `.venv/bin/python tools/stop_runner.py`; a keeper ends with it), then its sandbox (`DISPLAY=:N linux/sandbox.sh --stop`),
  then close its window.
- **Slow pages.** On a good exit the launcher's window appears within ~10 s and its page within ~1 min; Google answers within a
  few seconds. Much slower is the tunnel: `sudo linux/tunnel_check.sh` (read-only), then reconnect: stop the sandbox, then
  `sudo linux/vpn_netns.sh down N`, `up N`, `connect N`. Mysterium's gateways lose 10-37% of packets on bad days.
- **DNS through the tunnel:** the sandbox retries a lost lookup after 1 s (glibc's 5 s stalled pages 5-15 s and the launcher
  showed "Error 404"). A tunnel made before 749ff30 keeps its old resolver until its next `up`.
- **A new VPN exit.** When the exit IP changes, the runner opens the launcher, takes Google's sign-in as far as it can, and waits
  for the owner (`ALERT new_vpn_exit`): sign in on the display (Google, and any check it asks for).
- **Another exit on purpose** (a Google robot check on this one): stop the sandbox, then
  `sudo linux/vpn_netns.sh connect N CA <city>` with another city (`quebec`, `montreal`, `toronto`, `ottawa`, `calgary`,
  `vancouver`).
- **A launcher stuck on an empty list or a white page:** reload it with Ctrl+R (focus it first), or start it again (4.4). A page
  white in patches after the sign-in is handled (`--ui-disable-partial-swap`); a first launcher white for minutes too
  (`--no-proxy-server`; `own_display.sh` waits 180 s for it).
- **Keyboard focus:** 4.4's `xdotool windowfocus`.
- **A black display.** The kernel logs `Xwayland[<pid>] context reset due to GPU hang` (`journalctl -k -b | grep 'GPU hang'`).
  Most pass; when the display stays black, the keeper restarts the runner, the sandbox and the display's Xwayland (each restart
  means a new Google sign-in, which Google may ask the owner to verify). Part 1.5's timeout makes them rare (6 a day at 640 ms
  on linux-B).
- **`no such table: crawls`** or an empty item table: the database wasn't loaded: `.venv/bin/python sync_client.py --bootstrap`
  in the display's checkout (a name the server has no data from), or `.venv/bin/python build_game_items.py` for the items.
- **A setup stop in new-to-fm** (the controls guide, the options, the key bindings): each step reads the screen and acts only
  when its setting isn't so yet; run it again from that step (`new-to-fm/README.md`, "When a stage stops").
- **How human the keys were:** `new-to-fm/README.md`, "How human the keys were" (`new-to-fm/input_review.py`).
- **Details and reasons:** `linux/RUN_ON_OWN_DISPLAY.md` (the display, its sandbox, the sign-in), `LINUX_PORT.md`.
