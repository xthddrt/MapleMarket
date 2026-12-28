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
| 4 | Each display: VPN, build, sign-ins, game, FM, runner | agent, with the **owner** for the sign-ins (and a PC's first VPN approvals) | ~30 min + ~20 min to the FM |
| 5 | Deleting a display | agent, on the **owner's** word | ~1 min |
| 6 | A display made before 2026-12-03: rebuilt from its own installer, a checkout of its own | agent, on the **owner's** word | ~15 min + ~1 min |
| 7 | What is walled off, and the checks | - | - |
| 8 | Troubleshooting | - | - |

**Owner** marks a step only the owner does: passwords, approvals, sign-ins, terms, account pages, which display to delete. An
agent never types a password or a verification code, never accepts terms for the owner and never solves a CAPTCHA.

## 0. Have these ready (owner)

- **The agent:** the Claude desktop app on the PC, signed in (an agent does parts 1-4 with the owner).
- **GitHub:** the owner's GitHub sign-in, approved once per PC in a browser (part 2).
- **The server token** (part 3): a way to read it, from the server or from a working scraper.
- **The PC's name** and **its limit**: each display has a machine name for the server, `<pc>-<N>` (`mini-4-8`: letters,
  digits, `-` and `_` only, never used before by any display), and a name on the server's PCs tab of the owner's choosing,
  `<pc>.<k>` (`mini-4.1`). The limit (`max_displays`, part 3): 3 displays on each Mini and on WORK, 4 on a HOME PC
  (HOME-1: 6; HOME-2 has 7 displays).
- **For each display:** a Google account made for it alone (never one used anywhere else, never the owner's own), and the
  owner's phone for Google's checks. Nexon's account is made from that Google login on the display itself (part 4.4).
- **The VPN:** a Mysterium sign-in for each display that runs at the same time (a Mini has 2 for its 3 displays, passed
  between them). The build takes a stopped display's, or that of one it deletes, by itself; one deleted earlier left its own on
  the PC, moved by hand. Only where there is none does the owner approve a link in a browser (part 4.2).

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
   sudo apt install git gh curl openssl xwayland x11-utils xdotool bubblewrap passt nftables winetricks iw python3.12-venv python3.12-dev build-essential
   ```
   (`nftables`: the sandbox's fence around the LAN is `nft` rules, and a display's sandbox doesn't start without it; a
   minimal Ubuntu install may not have it.)
   - **Wine 11** from WineHQ (`winehq-stable`, it installs to `/opt/wine-stable`; it needs 32-bit packages too):
     ```bash
     sudo dpkg --add-architecture i386 && sudo mkdir -pm755 /etc/apt/keyrings
     ```
     ```bash
     wget -O - https://dl.winehq.org/wine-builds/winehq.key | sudo gpg --dearmor -o /etc/apt/keyrings/winehq-archive.key -
     ```
     ```bash
     sudo wget -NP /etc/apt/sources.list.d/ https://dl.winehq.org/wine-builds/ubuntu/dists/noble/winehq-noble.sources
     ```
     ```bash
     sudo apt update && sudo apt install --install-recommends winehq-stable
     ```
     Check: `/opt/wine-stable/bin/wine --version` prints `wine-11.0` (or a newer 11.x).
   - **Google Chrome** (`/usr/bin/google-chrome`; its package adds Google's own source, so it updates with the rest):
     ```bash
     wget -P ~/Downloads https://dl.google.com/linux/direct/google-chrome-stable_current_amd64.deb && sudo apt install ~/Downloads/google-chrome-stable_current_amd64.deb
     ```
   - **Mesa** from Ubuntu 24.04's updates (`libgl1-mesa-dri`, `mesa-vulkan-drivers`); the game draws through Vulkan (DXVK):
     ```bash
     sudo apt upgrade
     ```
   - **`mystvpn`**, the Mysterium VPN's Linux CLI (scrapers only), from its releases on GitHub
     (https://github.com/mysteriumnetwork/mysteriumvpncli); 0.3.2 is the version the fleet runs. It brings `wireguard-tools`:
     ```bash
     cd ~/Downloads && curl -fLO https://github.com/mysteriumnetwork/mysteriumvpncli/releases/download/0.3.2/mystvpn_0.3.2_amd64.deb && curl -fLO https://github.com/mysteriumnetwork/mysteriumvpncli/releases/download/0.3.2/mystvpn_0.3.2_amd64.deb.sha256
     ```
     ```bash
     cd ~/Downloads && sha256sum -c mystvpn_0.3.2_amd64.deb.sha256 && sudo apt install ./mystvpn_0.3.2_amd64.deb
     ```
     (`sha256sum -c` must print `OK`; anything else, don't install it.)
5. **Intel graphics (i915)**, after part 2 (part 8, "A black display").
   **A Mini:** the GPU's switching between programs every 1 ms off (owner, 2026-12-28; OWNER_DECISIONS 347), and not the longer
   timeout below (Mini-2 runs this at the driver's own 640 ms):
   ```bash
   sudo cp ~/MapleMarket/linux/i915-timeslice.service /etc/systemd/system/ && sudo systemctl enable --now i915-timeslice.service
   ```
   Check: `cat /sys/class/drm/card*/engine/rcs0/timeslice_duration_ms` prints `0`. Undo: `sudo systemctl disable --now
   i915-timeslice.service` (back to 1). It makes the hangs fewer at best, it doesn't end them: `linux/MULTI_DISPLAY_PERFORMANCE.md`,
   "Mini-2's GPU hangs".
   **Any other PC:** a longer GPU preemption timeout (640 ms to 5 s):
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
7. **Memory: the desktop's extras off. The default on every game PC** (owner, 2026-12-12). After part 2, no sudo: the
   calendar and address services, the file indexer, update pop-ups, desktop icons and the phone/camera watchers off, now and
   at every login:
   ```bash
   ~/MapleMarket/linux/memtrim.sh --apply
   ```
   `linux/new_display.sh` (part 4) also runs it each time it builds a display, and `linux/setup_own_display.sh` shows a
   TODO while any of them is on. Optional, each PC's own choice: `--close-chrome` also closes the desktop's own Chrome
   (never a display's), on a PC where nobody browses on the desktop or uses Claude in Chrome there (~0.9 GB with its swap).
   **A Mini (8 GB):** the agreed setup also closes it, adds compressed swap (zram) and replaces the Claude app, in that
   file's order: `linux/MINI_PC_MEMORY.md`.
   Check: `linux/memtrim.sh --check` prints nothing (or `linux/memtrim.sh` shows each one off). Undo:
   `linux/memtrim.sh --undo`. What each step saved: `linux/MULTI_DISPLAY_PERFORMANCE.md`.
   And the system services the game PC doesn't use (owner's sudo):
   ```bash
   sudo systemctl disable --now cups cups-browsed ModemManager avahi-daemon fwupd kerneloops
   ```

## 2. The code (once)

First the owner's GitHub sign-in (**owner**: approve the code it prints, in a browser):
```bash
gh auth login --hostname github.com --git-protocol https --web
```
Then git uses that sign-in, with no prompt (each display's start pulls main with it, `linux/pull_main.sh`, and can't
answer a password prompt):
```bash
gh auth setup-git && git ls-remote https://github.com/xthddrt/MapleMarket HEAD
```
(`git ls-remote` prints one line, a commit and `HEAD`; `Repository not found` means the sign-in can't see the repo.)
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
`~/client-server`, with its own `.venv` made there (its README): then the sandbox records the full traffic.

Then part 1.5's GPU service and part 1.6's check.

**This PC's Claude without the desktop app** (the app holds ~1.3 GB RAM + 0.6 GB swap; Claude Code under Remote Control
~0.3 GB, reachable from the phone and by the other sessions the same way): `linux/MINI_PC_MEMORY.md`, step 3.

## 3. The PC's config and the server token (once)

1. **The PC's config**, with only what every display on this PC has alike:
   ```bash
   cp linux/config.local.example.json config.local.json && chmod 600 config.local.json
   ```
   | Key | Value |
   |---|---|
   | `server`, `server_ip` | as in the example |
   | `token` | **owner**: step 2 |
   | `max_displays` | `3` on the Minis and WORK (three accounts, two running), `4` on a HOME PC (HOME-1: `6`; HOME-2 has 7 displays) |
   | `interval_s`, `launcher_command`, `minimap_pinned` | as in the example |
   | `ocr_threads` | `2` on a CPU of 4 threads (`nproc` prints `4`) running two displays; else as in the example (`3`) |

   No `machine`, `google_account` or `wine_prefix` here: those are each display's own (part 4). A display's builder
   copies these keys (but `max_displays`) into its own config (4.3), so set them first; a display built already: its own
   `~/MapleMarket-N/config.local.json`, read at the runner's start. (Why `ocr_threads` 2: `MULTI_DISPLAY_PERFORMANCE.md`.)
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
- **Its machine name** (`--machine`): `<pc>-<N>` (`mini-4-8`), never used before by any display on any PC; if it was, the next
  number the server has never seen (`mini-9-9` is Mini-9's `:5`). Letters, digits, `-` and `_` only: the server refuses any
  other name, every upload `HTTP Error 400`. The builder asks the server and refuses a name it has data from (a new database
  numbers its rows from 1 again, and under an old name they would overwrite that one's).
- **Its name on the PCs tab** (owner): `<pc>.<k>` (`mini-4.1`), one line in `central_server.py`'s `PC_NAMES`
  (`"mini-4-8": "mini-4.1"`), and on a Mini or WORK its slot in `MINI_ROTATIONS` there (its 16 h shift); on the server once
  `deploy/push_server.py` has run from a PC with the Lightsail key, on the **owner's** go-ahead (a deploy restarts the live
  server). A display it replaces goes into `PCS_RETIRED`, off the tab (its rows stay).
- **Its account** (`--account`): the Google account made for it (part 0).
- **Scraper or buyer.** A buyer has no VPN (it buys from the home line): after 4.3 stops at the VPN, set `"vpn_netns": false`,
  `"scrape_only": false`, `"money_account": true` and `"buy_live": true` in `~/MapleMarket-N/config.local.json`, then run 4.3 again.
  Where 4.3 finds a sign-in to take (4.2) it doesn't stop there but builds to the end as a scraper. Then, before anyone signs in:
  set the four keys, stop the sandbox (`DISPLAY=:N linux/sandbox.sh --stop`), give a stopped display its sign-in back
  (`sudo linux/vpn_netns.sh take OLD N`), install the shift timer again without `:N` in OLD's group (4.7), and start the
  launcher (4.4).

### 4.2 Its VPN (scrapers)

The build (4.3) sees to it: when `mmN` has no Mysterium sign-in, it takes that of a display it deletes on the owner's word, or
of a stopped display here (`:N` then joins that one's group in the PC's shift timer, which passes the sign-in on at each turn).
Never ask the owner for a new one while a stopped display here holds one (owner, 2026-12-27). By hand:
- **No sign-in here to take** (`sudo ~/MapleMarket/linux/vpn_netns.sh plans` lists every tunnel's, deleted displays' too; `-`:
  none) **(owner):** run this and approve the link the second prints, in a browser:
  ```bash
  sudo ~/MapleMarket/linux/vpn_netns.sh up N
  ```
  ```bash
  sudo ~/MapleMarket/linux/vpn_netns.sh auth N
  ```
- **A stopped or deleted display's:** `sudo ~/MapleMarket/linux/vpn_netns.sh take N OLD`. Its exit history stays behind, so the
  new account keeps none of the old one's IPs. One sign-in is never in two tunnels at once: that breaks both.

The tunnel connects by itself when the build and the sandbox need it: on its last exit when it can, else on the first one in
Canada or the US within 200 ms of the game (one the display had before: at any speed), else on the fastest of 3.

### 4.3 Build it

A dry run first (it changes nothing), then for real:
```bash
cd ~/MapleMarket && linux/new_display.sh N --machine <pc>-<N> --account <google account> --dry-run
```
```bash
cd ~/MapleMarket && linux/new_display.sh N --machine <pc>-<N> --account <google account>
```

**It asks about every other display on this PC first** (owner, 2026-12-03). For each one it shows the account, name, checkout,
size, last use, and whether it is running, and asks: delete it fully, or keep it. Either way the new display is walled off from
it. Deleting is for good: its Wine prefix, Chrome folder, identity and game marks, checkout (logs, captures, database) and VPN
tunnel (part 5).
- At a terminal, it asks the owner one display at a time, then once more ("type yes").
- Run by an agent, it stops (exit 6) with the list: the agent runs it again with the owner's answer, `--keep-others` (none
  deleted) or `--delete-others 6,7` (those deleted, the rest kept). The owner asking for a new display, or for broken ones to
  be replaced, is that answer: CLAUDE.md, "A new display, or one replaced", says which to delete. A running
  display is never deleted: stop it first (part 8, "Stopping a display").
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
   prefix), the installer deleted, and the display's database loaded from the server (`sync_client.py --bootstrap`);
6. the desktop's extras off (part 1, step 7), and the launcher started for the sign-in (4.4).

Stopped half way (exit 4: no VPN sign-in yet, a slow download): fix what it says, run it again; each step done is skipped.

### 4.4 First start and the owner's sign-ins

`new_display.sh` starts the launcher at the end of a new display's build (`--no-launcher` leaves it off), so its window is up
for the sign-in at once. Again by hand, if it was closed:
```bash
cd ~/MapleMarket-N && MM_DISPLAY=:N systemd-run --user --scope --quiet --unit=mmN-launcher-$(date +%H%M%S) linux/own_display.sh linux/nexon-launcher
```
The window `Xwayland on :N` opens with the launcher's login page. **The owner**, in that window:
1. **Continue with Google** in the launcher. The display's Chrome opens: its first-run terms (accept or not: the owner's call),
   then the sign-in with the display's account, and any check Google asks for (phone).
2. **Nexon's "Create Your New Account"** pages in the launcher: country (the VPN exit's: Canada or the US), date of birth,
   a name of 2-64 characters, the terms, the picture check. Then the launcher is signed in (its account name top right).

**Nexon's create page fails on the VPN** with a system error (codes 2024 and 1902 on work-1 `:5`, on several exits,
2026-12-03; it went through on the PC's own line): first another exit (part 8, "Another exit on purpose"). Still failing: the
sign-up on this PC's own line, **only on the owner's OK, each time** (the new Nexon account's first address is then the home
line's, which otherwise only buyer/seller displays use, and a scraper the owner allowed). Everything else of the sandbox stays
as it is (its identity, its fence, the trackers blocked). No runner on the display meanwhile:
1. Its Chrome and launcher closed, its sandbox stopped:
   ```bash
   cd ~/MapleMarket-N && MM_DISPLAY=:N linux/own_display.sh .venv/bin/python -c "import account_recover_mac as a; a.close_signin_browser(print); a.close_launcher(print)"; DISPLAY=:N linux/sandbox.sh --stop
   ```
2. Its config kept, then made a buyer/seller's for the sign-up (`home_line.py` puts only these on the PC's line, and a
   scraper the owner allowed):
   ```bash
   cd ~/MapleMarket-N && cp -p config.local.json ~/.config/maple-sandbox-N/config-before-home-line.json
   ```
   In `config.local.json`: `"vpn_netns": false`, `"money_account": true`, `"scrape_only": false`.
   `python3 home_line.py config.local.json` prints `home`.
3. Chrome on Nexon's create page, in the sandbox (`:5`'s Chrome folder has no `-5`); **the owner** signs up there with
   Google, as the display's account:
   ```bash
   cd ~/MapleMarket-N && MM_DISPLAY=:N systemd-run --user --scope --quiet --unit=mmN-signup-$(date +%H%M%S) linux/own_display.sh linux/sandbox.sh google-chrome --ozone-platform=x11 --user-data-dir=$HOME/.config/google-chrome-maple-N --profile-directory=Default https://www.nexon.com/account/en/create
   ```
4. Straight after: Chrome closed and the sandbox stopped (as 1), and the config put back, so the next start is on the VPN:
   ```bash
   cd ~/MapleMarket-N && cp -p ~/.config/maple-sandbox-N/config-before-home-line.json config.local.json && python3 home_line.py config.local.json
   ```
   (`vpn`.) Then 4.5: the launcher signs in on the VPN with the Nexon account now made.

Sign in with the account given to `--account`. Another one: the display's config and its identity folder must be renamed to it
before the runner starts (ask the agent).

A display has no window manager: a click doesn't give a window the keyboard. When typing goes to the wrong window:
`DISPLAY=:N xdotool windowfocus <window id>` (ids: `DISPLAY=:N xwininfo -root -tree`).

### 4.5 The game, to character select

**The runner does 4.5 and 4.6 by itself** at its first start on an account with no character (`new_account.py`;
`new-to-fm/README.md`, "From the runner: end to end"): once the launcher is signed in (4.4), go on at 4.7. Without a runner on the
display, the same steps by one command, nothing typed:
```bash
cd ~/MapleMarket-N && MM_DISPLAY=:N systemd-run --user --scope --quiet --unit=mmN-tocs-$(date +%H%M%S) linux/own_display.sh .venv/bin/python new-to-fm/to_character_select.py
```
It signs in with Google if the launcher asks (the display's account), then on the games page: the **MapleStory** tab
(bottom left), **Classic World**, **DOWNLOAD** (**PLAY NOW** on a Nexon account that never played), the Download
window's **Download**, the game's download waited for (~1.1 GB through the VPN), **PLAY**. It closes the sign-in Chrome
once the launcher is signed in and the launcher once the game is up (~1 GB each; the game keeps running), then logs in:
**Login**, the **WINDIA** tab, a channel (18, or the first one lit), and stops at character select:
`AT CHARACTER SELECT`. `STOPPED` says why (the owner's part, a Google check or a Nexon account not made yet, it only
says).

By hand, the same clicks. Take care at the world/channel screen: a new account's client can open on another world's
channels; a channel picked there makes the character on that world, not Windia's market. Click the **WINDIA** tab first.

### 4.6 A new account to the Free Market

A new account has no character. `new-to-fm/README.md` takes it from character select (4.5) to the FM by itself (~20 min):
```bash
cd ~/MapleMarket-N && DISPLAY=:N MM_NESTED=1 systemd-run --user --scope -p MemoryMax=2G .venv/bin/python new-to-fm/new_to_fm.py NAME1,NAME2,NAME3 --slot 1
```
It ends with `IN THE FREE MARKET`; a stage that stops says how to go on (`--from <stage>`). Without names it makes up its own.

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

**On a PC with shifts**, its shift timer starts and stops the displays. It must name every display that follows them and no
deleted one (each look stops at a display without a checkout). 4.3 adds `:N` only when it took a stopped display's sign-in;
otherwise, and on a new PC, install it with the PC's groups (`+` joins displays that pass sign-ins between them; the groups it
has now: `linux/AFTER_REBOOT.md`, step 4):
```bash
cd ~/MapleMarket && linux/shift_follow.sh 5+6+7 --install
```

### 4.8 Watch it

In `~/MapleMarket-N/logs/`: `crawl_*.log` (each room read), `keep_runner_N.log` (restarts), `sync.log` (a `sync: N rows`
line each minute; `HTTP Error 401` means the token is wrong, `HTTP Error 400` a machine name the server refuses: 4.1).
The display appears on the server's PCs tab with its first log lines, under its `PC_NAMES` name once the server has it
(else its machine name). Then `python3 ~/MapleMarket/linux/display_walls.py` once more: `nothing shared`.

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
launcher and Wine make once per install (listed at the top of `linux/display_walls.py`): to the game, every display copied from
one prefix was one install (the three accounts blocked from 2026-11-30 to 12-02 were made on copies of one played prefix). Such a
display still starts, and the report says `NOT built fresh`. For one built on 2026-12-02 from the PC-wide installer
(`~/.cache/maple-market/NexonLauncherSetup.exe`) it says `note :N was built from no installer of its own on record`, and
`SHARED ... one installer file` for two installed from one file. Rebuild each such display:

1. A dry run, then the rebuild:
   ```bash
   cd ~/MapleMarket && linux/new_display.sh N --rebuild --dry-run
   ```
   ```bash
   cd ~/MapleMarket && linux/new_display.sh N --rebuild
   ```
   Its checkout is the one whose config names its prefix (`python3 linux/display_walls.py checkout N`), found by its
   number only when none does (HOME-2's `~/MapleMarket-5` is `:9`'s). `--checkout DIR` only when that prints nothing;
   the builder refuses another display's. The old prefix is set aside next to the new one
   (`~/.wine-nexon-N.set-aside-<date>`), kept until the owner has it deleted (part 5; each set-aside is 2-6 GB: look at
   the free space first). What stays the display's: its checkout and config, its account and that account's identity,
   its Chrome sign-in (unless its Chrome folder is a copy of another display's: then it is set aside too and the owner
   signs the new one in), and the account's own game marks, without any value another account here has too.
2. Its first start and the game, as 4.4-4.5 (the runner's own sign-in does it while the Chrome is still signed in); then the
   runner, as 4.7.
3. Once every display of the PC is rebuilt: `python3 linux/display_walls.py` prints `nothing shared`, and the old PC-wide
   installer can go (the owner's word): `rm ~/.cache/maple-market/NexonLauncherSetup.exe`. A line `LINKED ... the same maple_ur`
   between two accounts whose prefixes were both built fresh means the game made it from the PC's own hardware, not a copy: tell
   the owner.

### 6.2 A checkout of its own, `~/MapleMarket-N`

A display made before 2026-12-03 may run in the PC's own checkout `~/MapleMarket` (`:5` on most PCs: the report's `note ... is a
display's checkout and the PC's own`), or in a checkout named after another number. Each goes to `~/MapleMarket-N`:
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

The machine name stays, so its uploads go on under it. It refuses a running display, and any program using a checkout to be
renamed or holding open a database or state file to be moved (another display's buyer reading its database: it lists them); a
file of `~/MapleMarket`'s `logs/` or `captures/` held open stays there, the rest moves. The display's own timers that run from
there (made with `systemd-run`) are stopped first and made again from `~/MapleMarket-N` after, the same schedule; one from a
unit file stops the move, as a buyer's `mm-buyer-report-N`: `linux/buyer_report_timers.sh N --uninstall` before the move,
`linux/buyer_report_timers.sh N` after it. Another checkout's config path into what moved (a buyer's `crawl_db`) is
made to name the new place, each change shown. Then its runner starts from `~/MapleMarket-N` (4.7), and the report has no
`note ... the PC's own` line.

## 7. What is walled off

**Each display's own, written by it, seen by no other:** its checkout `~/MapleMarket-N` (its `config.local.json` with its name
and account, logs, captures, `market.db`), its Wine prefix `~/.wine-nexon-N` (the game, the launcher, everything they write), its
Chrome folder `~/.config/google-chrome-maple-N` (`:5`: no `-5`), its sandbox state `~/.config/maple-sandbox-N` (each account's
identity: machine id, MAC, host name, board, Windows ids; each account's game marks), its VPN namespace `mmN` with its own
exit history (its Mysterium sign-in may be passed on, 4.2), its X server `:N`, its systemd scopes `mmN-*`, and its own download
of Nexon's installer (deleted once installed: each download has its own sha256).

**Inside its sandbox** (`linux/sandbox.sh`), the game, the launcher and Chrome see none of the home folder but their own prefix
and Chrome folder, their own nxl:// handler file (written for the display: the PC's can name another display's prefix), their
own `/tmp` with only their own X socket, no `/run/user` (no D-Bus, keyring or agents), their own
network (pasta, inside the display's VPN), their own identity, and the real CPU and GPU.

**Made unique for a new account, by itself, at its display's first start** (`linux/sandbox_identity.py`, details in
`linux/RUN_ON_OWN_DISPLAY.md`): its Windows user name (`C:\users\<name>`, the build's profile folder renamed to it), its LAN
address and router (pasta, DNS, the fence), a board, BIOS and install date of this PC's CPU generation, the graphics card's own
Windows name, and its own machine-id, MAC, host name and MachineGuid. Its first VPN exit is a connection of its own, which may be
an exit another display has or had (owner, 2026-12-07; `linux/vpn_netns.sh`, the build's own exits forgotten). An account that
already has an identity keeps it on a new display (the same account looks like the same machine); `rehardware` redoes one on the
owner's word. Check it once the sandbox runs: `python3 linux/sandbox_audit.py :N` (`winuser`, `lan`, `board`, `gpu`, `walls`).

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

- **After a reboot or a power cut** a PC set up by `linux/AFTER_REBOOT.md` comes back by itself; `linux/after_reboot.sh` says
  how it went. On any other nothing starts by itself (the keepers are `systemd-run` scopes, gone with the session).
  Log in to the desktop (each display is a window of that session), then start each display's keeper (4.7). Its X server,
  sandbox and VPN tunnel come back by themselves (the sandbox brings `mmN` up and connects it, on its last exit when it
  can); a new exit means a Google sign-in ("A new VPN exit" below).
- **Two displays lag** (a PC of 4 threads and 8 GB): `linux/MULTI_DISPLAY_PERFORMANCE.md`, what helped on work-1 and what
  didn't. First: no Nexon launcher or sign-in Chrome left open once the game runs (~1 GB each; how to find and close one
  there), and `ocr_threads` 2 (part 3).
- **Stopping a display.** Its runner and keeper (in its checkout: `touch stop_after_pass.txt`, after the pass, or
  `stop_now.txt`, after the room in hand; at once: `systemctl --user stop 'mmN-keeper-*'`, or it starts the runner again, then
  `.venv/bin/python tools/stop_runner.py`), then its sandbox (`DISPLAY=:N linux/sandbox.sh --stop`), then close its window.
- **Slow pages.** On a good exit the launcher's window appears within ~10 s and its page within ~1 min; Google answers within a
  few seconds. Much slower is the tunnel: `sudo linux/tunnel_check.sh` (read-only), then reconnect: stop the sandbox, then
  `sudo linux/vpn_netns.sh down N`, `up N`, `connect N`. Mysterium's gateways lose 10-37% of packets on bad days.
- **DNS through the tunnel:** the sandbox retries a lost lookup after 1 s (glibc's 5 s stalled pages 5-15 s and the launcher
  showed "Error 404").
- **A new VPN exit.** When the exit IP changes, the runner opens the launcher, takes Google's sign-in as far as it can, and waits
  for the owner (`ALERT new_vpn_exit`): sign in on the display (Google, and any check it asks for).
- **Another exit on purpose** (a Google robot check on this one): stop the sandbox, then
  `sudo linux/vpn_netns.sh connect N CA <city>` with another city (`quebec`, `montreal`, `toronto`, `ottawa`, `calgary`,
  `vancouver`), or `connect N US <state>` (`oregon`, `washington`, `california`, `nevada`, `idaho`, `utah`).
- **A launcher stuck on an empty list or a white page:** reload it with Ctrl+R (focus it first), or start it again (4.4). A page
  white in patches after the sign-in is handled (`--ui-disable-partial-swap`); a first launcher white for minutes too
  (`--no-proxy-server`; `own_display.sh` waits 180 s for it).
- **Keyboard focus:** 4.4's `xdotool windowfocus`.
- **A black display.** The kernel logs `Xwayland[<pid>] context reset due to GPU hang` (`journalctl -k -b | grep 'GPU hang'`).
  Most pass; when the display stays black, the keeper restarts the runner, the sandbox and the display's Xwayland (each restart
  means a new Google sign-in, which Google may ask the owner to verify). It stays black from that Xwayland's third hang on: the
  kernel gives a program no GPU after three. Part 1.5's settings don't end them (linux-B: up to 335 a day at the 5 s timeout,
  worst with the Claude app open beside 2 games: `linux/close_gpu_apps.sh`; still 8 to 9 an hour with the 1 ms switching off).
- **`no such table: crawls`** or an empty item table: the database wasn't loaded: `.venv/bin/python sync_client.py --bootstrap`
  in the display's checkout (a name the server has no data from), or `.venv/bin/python build_game_items.py` for the items.
- **A setup stop in new-to-fm** (the controls guide, the options, the key bindings): each step reads the screen and acts only
  when its setting isn't so yet; run it again from that step (`new-to-fm/README.md`, "When a stage stops").
- **How human the keys were:** `new-to-fm/README.md`, "How human the keys were" (`new-to-fm/input_review.py`).
- **Details and reasons:** `linux/RUN_ON_OWN_DISPLAY.md` (the display, its sandbox, the sign-in), `LINUX_PORT.md`.
