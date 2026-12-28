# Running the game on its own display (nested Xwayland)

This is how the MapleStory client, its Nexon launcher and the Google sign-in run inside their own window on the
desktop, so the owner can keep using the PC. Everything the scraper does (clicks, keys, screenshots) stays inside
that window. It is written so another agent can repeat it exactly.

## Quick start

A new PC or a new display: `linux/NEW_PC_SETUP.md`, from its part 1 (the PC) or part 4 (a display). Each display runs from
its own checkout, `~/MapleMarket-N`, built by `linux/new_display.sh`; `~/MapleMarket` is the PC's own (code, `.venv`, the
PC config with the server token). A display ready to run:

```
cd ~/MapleMarket-N && MM_DISPLAY=:N linux/setup_own_display.sh     # every line ok, or a TODO with what does it
```
```
systemd-run --user --scope -q --unit=mmN-keeper-$(date +%H%M%S) bash -c 'cd ~/MapleMarket-N && MM_DISPLAY=:N setsid nohup linux/keep_runner.sh 24 >/dev/null 2>&1 </dev/null & disown'
```

- **Google account:** each display's own, `google_account` in its `config.local.json`. The launcher signs in with "Continue
  with Google", and the runner picks that account in "Choose an account". Only the owner types its password.
- **Files git doesn't hold:** each display's `config.local.json` is its own file (mode 600: the PC config's keys, then its
  name, account and prefix), never a link to another checkout's; its `.venv` is a link to the PC's.

The sections below use the first PC's names, display `:5` in `~/MapleMarket` with `~/.wine-nexon` and
`~/.config/google-chrome-maple`. That `:5` moved to `~/MapleMarket-5` on 2026-12-03: read `~/MapleMarket-N` on every display,
and on one built since then also `~/.wine-nexon-N` and `~/.config/google-chrome-maple-N` (`:5`: no `-5` on the Chrome folder).
Displays are `:5` to `:19`.

## What it looks like

- The owner's desktop is a GNOME **Wayland** session (display `:0` is the desktop's own Xwayland).
- A second, separate X server runs as a normal window on that desktop: **"Xwayland on :5"**, 1440 x 900.
- The game, the launcher and a dedicated Chrome all open *inside* that window, on display `:5`.
- The scraper talks only to `:5`. A window over it on the desktop does not stop it.
- Another display on the same PC is the same with its own number, checkout, prefix and Chrome folder.

## The pieces (all in this repo)

| File | What it does |
|---|---|
| `linux/own_display.sh` | Starts `:5` if it isn't up, keeps it up, points Wine's browser at `linux/xdg-open`, sets the environment, then runs the command you give it. **Always start runs through this.** |
| `linux/nexon-launcher` | Starts the Nexon launcher under Wine. On a game's display it adds flags so the launcher page draws (no GPU, no occlusion check). `~/.local/bin/nexon-launcher` is a link to it. |
| `linux/sandbox.sh` | Walls in the display's Wine (launcher, game, anti-cheat) and the sign-in Chrome: one bubblewrap sandbox per display, kept up. See "The sandbox" below. |
| `linux/xdg-open` | Wine's browser inside the game's prefix. On a game's display, Google's sign-in and `http://127.0.0.1` / `localhost` pages open in that display's own Chrome, any other page isn't opened (a whole Chrome for it ran the PC out of memory). Anywhere else it calls the real `xdg-open`. |
| `game_io/linux.py` | The scraper's X11 input and screenshots. With `MM_NESTED=1` it takes the focus back when the desktop steals it and raises windows itself (there is no window manager on `:5`). |
| `room_mover.py` | With `"minimap_pinned": true`, drags the in-game minimap to the bottom right whenever it sees it elsewhere. |

## Requirements (this PC)

Set up by `linux/NEW_PC_SETUP.md` (parts 1 to 4); `linux/setup_own_display.sh` checks them.

- Ubuntu with GNOME on Wayland.
- `Xwayland` 23.2 (`/usr/bin/Xwayland`), plus `xdpyinfo` and `xwininfo` (package `x11-utils`).
- Wine 11 in `/opt/wine-stable` (`wine` on the PATH).
- Google Chrome (`/usr/bin/google-chrome`).
- A Wine prefix with the Nexon launcher and MapleStory installed: `~/.wine-nexon`.
- `~/.local/bin/nexon-launcher` linked to this repo's `linux/nexon-launcher`:
  ```
  ln -sf ~/MapleMarket/linux/nexon-launcher ~/.local/bin/nexon-launcher
  ```
- The repo's Python venv: `.venv/` (see README.md).
- `config.local.json` with at least these keys (other keys as in README.md; never copy its `token` anywhere):

  | Key | Value on this PC |
  |---|---|
  | `wine_prefix` | `"~/.wine-nexon"` |
  | `launcher_command` | `"/home/bob/.local/bin/nexon-launcher"` (`setup_own_display.sh` says TODO when it doesn't end in `nexon-launcher`: a killed block loop, below, leaves `relax/kf-launcher` there) |
  | `google_account` | the Google account the sign-in picks in "Choose an account" |
  | `minimap_pinned` | `true` (keep the minimap open, bottom right) |
  | `scrape_only` | `true` on a scraper |

## One-time setup: sign the display's Chrome in

The launcher's "Continue with Google" opens Google's page in a Chrome that belongs to `:5`
(`~/.config/google-chrome-maple`, profile "Profile 2"; `Default` on other displays). That Chrome has to be signed in to
`google_account` once, **by the owner, by hand**. Agents never type passwords. On a new display the owner does it at the
launcher's first "Continue with Google" (`linux/NEW_PC_SETUP.md`, 4.4). Without the launcher:

1. Start the display on its own:
   ```
   cd ~/MapleMarket && linux/own_display.sh true
   ```
   This opens the "Xwayland on :5" window and returns. The display stays up.
2. Open that Chrome inside its sandbox (started without `linux/sandbox.sh` it would go out on this PC's own address):
   ```
   DISPLAY=:5 linux/sandbox.sh google-chrome --ozone-platform=x11 --user-data-dir="$HOME/.config/google-chrome-maple" --profile-directory="Profile 2" https://accounts.google.com
   ```
3. The owner signs in, in that window, then closes Chrome.

Do **not** copy a signed-in Chrome profile into that folder instead. Google signs the copy out and blocks new
sign-ins for hours (seen 2026-11-12).

## Running the scraper on `:5`

```
cd ~/MapleMarket
linux/own_display.sh .venv/bin/python task_runner.py --mover --channel 1-40 --next oldest --repeat
```

(Another display: `MM_DISPLAY=:N` in front, from its own checkout.) What `own_display.sh` does, in order:

1. **Pulls the newest main** (`linux/pull_main.sh`; `MM_NO_PULL=1` skips it) and stops with exit 3 when Nexon blocked the
   display's account (`account_block.py`).
2. **Starts the display** if `xdpyinfo` can't reach it:
   ```
   WAYLAND_DISPLAY=wayland-0 setsid Xwayland :5 -geometry 1440x900 -decorate -ac -noreset
   ```
   - `-geometry 1440x900`: leaves room around the 1366 x 768 game window wherever Wine puts it.
   - `-decorate`: a normal desktop window with a title bar.
   - `-ac`: no X cookie; the socket is local only.
   - **`-noreset` is essential.** Without it the server resets every time its last client disconnects (between
     games, after every `xdpyinfo`), and each reset makes a new desktop window that GNOME raises over the owner's
     work.
   - `setsid`: the display outlives the command, so restarts of the game don't touch it.
   - Its output goes to `logs/xwayland.log`.
3. **Keeps it up.** A small loop checks every 5 s, reopens `:5` if its window was closed (that would end every
   game inside it; `"... :5 was gone: opened again"` in `logs/xwayland.log`) and sets it back to 1440x900 when the desktop
   shrank it below the game's room. `linux/backing_store.py` keeps covered windows' contents (else the launcher comes back white).
4. **Points Wine's browser at `linux/xdg-open`** (`HKCU\Software\Wine\WineBrowser`, `Browsers`), through the sandbox, which
   this starts, and *on* `:5`, so the prefix's background programs start there, not on the desktop.
5. **Sets the environment** for the command:
   - `DISPLAY=:5`
   - `MM_NESTED=1`
   - `MM_SANDBOX=linux/sandbox.sh` (its full path)
   - `MM_CHROME_DIR=~/.config/google-chrome-maple`
   - `MM_RESTART_GUARD_MIN=5`
   - `MM_LAUNCHER_WAIT_S=180`
   - It also **unsets `WAYLAND_DISPLAY`**, so Wine and the scraper don't treat the desktop as theirs.
6. **Runs your command.** When it ends, the keeper loop stops; the display stays.

During a run:

- The scraper's client restart (`account_recover_mac.py`) runs the sandbox's own `linux/nexon-launcher`, through the
  sandbox, whatever `launcher_command` says. On a game's display, `linux/nexon-launcher`
  adds `--disable-gpu --disable-features=CalculateNativeWinOcclusion --disable-backgrounding-occluded-windows
  --disable-renderer-backgrounding --ui-disable-partial-swap`. Without these the launcher page stayed white until a real
  click, or white in patches after the sign-in.
- "Continue with Google" calls Wine's browser, which is `linux/xdg-open`. On `:5` it opens the sign-in in the `:5`
  Chrome, and the scraper picks `google_account` in "Choose an account". Every call is logged to `logs/xdg-open.log`
  with its `DISPLAY`.
- The game draws with the GPU (Vulkan through DRI3) inside `:5`.

## The sandbox

Owner, 2026-11-16: programs in the game's display must not reach anything outside it. `own_display.sh` sets
`MM_SANDBOX=linux/sandbox.sh`; `linux/nexon-launcher`, its `wine reg add` and the scraper's sign-in Chrome then run
inside one bubblewrap sandbox per display (started on first use, kept up like the display; `logs/sandbox-5.log`).

- **Inside:** this display's X socket and no other, the Wine prefix, the display's Chrome folder, of the repo's `linux/`
  only `nexon-launcher` and `xdg-open` (read-only), `logs/xdg-open.log`, the display's own `nxl://` handler file (read-only),
  `/usr` `/etc` `/sys` read-only, `/opt` with Wine and Chrome only, the GPU, and the internet only, through pasta (package
  `passt`): its own interface, address (the account's own LAN address, below; 10.0.2.15 for an identity from before
  2026-12-05) and MAC; no route to this PC's localhost services, no abstract sockets outside.
- **Its own residential VPN, required** (owner, 2026-11-21): the sandbox's
  network lives in the namespace `mm<display>` of `linux/vpn_netns.sh`, with its own Mysterium tunnel (Linux CLI
  `mystvpn`, its own sign-in in `/root/mystvpn-mm<display>`). Its programs can send only through that tunnel (kill
  switch); no connected tunnel, no sandbox. Two exceptions use this PC's own line (`"vpn_netns": false`, `home_line.py`): a
  buyer/seller display, and a scraper whose `"scraper_home_line"` holds the owner's own words. The game learns its public IP
  at start, so restart it after a tunnel changes. Once per display, then again after a reboot or a Wi-Fi change (`up`,
  `connect`; `linux/sandbox.sh` does both by itself when the tunnel is down):

      sudo linux/vpn_netns.sh up 5                  # the namespace
      sudo linux/vpn_netns.sh auth 5                # once: approve the printed link in a browser
      sudo linux/vpn_netns.sh connect 5 CA calgary  # country, optional city (mystvpn cities --country CA)
      sudo linux/vpn_netns.sh status 5              # the IP seen from inside
      sudo linux/vpn_netns.sh history 5             # the exit IPs this display's sandbox has run under, newest first

  (`logout`, `down`, `take`, `forget`, `countries`, `places` and the rest: the script's header.)

  **Which exit `connect` takes:** only in `VPN_COUNTRIES` (Canada and the US; `countries N` for one display), never one of
  `BLOCKED_EXITS`. First the saved Mysterium connection (same IP, also after a drop or a reboot; `logout` and `down`
  without `keep` end it), then, with no country given, the display's own last 3 cities, this PC's `places` and `FAST_PLACES`. It
  measures at most 3 exits and keeps the first that answers the game's server within 200 ms, or an IP this display had
  before at any speed; none: the fastest. `mystvpn` can't ask for a particular IP, only country and city. Displays may share
  an exit IP (owner, 2026-12-07), but one saved connection is never up in two tunnels: that breaks both.

  **Restarting the display, the sandbox or the game keeps the tunnel and its IP.** A new exit comes from `connect`, or when
  the tunnel is taken down for one: by the runner when the exit moved, reaches nothing, or Google asks for a check (2 and 4
  below); by the keeper when it reaches nothing; by `sandbox.sh` when it is blocked or outside `VPN_COUNTRIES`. Each sandbox
  start (`check`) notes its exit IP in `/root/mystvpn-mm<display>/exit-history`.

  **A new exit IP means the owner signs in** (owner, 2026-11-23): Google asks to
  verify the account on an address it hasn't seen. `account_recover_mac` keeps each account's signed-in exits in
  `logs/signed_in_exits.json` (the exit as the internet sees it: `vpn_netns.sh status`, "seen from inside"; an exit can change by
  itself with the tunnel up, `mystvpn` still saying the old IP). When the game has to
  be started on an exit not in it, the runner opens the launcher, goes as far as it can by itself (Continue with Google, the
  account), raises the alert `new_vpn_exit` (the log and a desktop notification, again every 10 minutes) and waits up to 2 hours
  for the launcher's PLAY without quitting the launcher under the owner; then it plays, records the exit and scrapes.

  **What Google asks on a new exit, and who does each step.** Only some accounts are asked:
  1. Launcher, **Continue with Google**; Chrome's **Choose an account**, the account: the runner.
  2. **Sign in / Email or phone** (Google forgot the account): the runner goes back and picks the account once more, then
     restarts everything onto a new exit, up to 3 times (`EMAIL_RESTARTS`), nothing typed; after that the owner
     (`tests/test_google_address_page.py`).
  3. **Welcome / Enter your password**: the owner types it, after one restart onto a new exit as in 4. Agents never type a
     password.
  4. Any **Verify it's you** (a phone prompt with a number to tap, a code to a recovery phone): one restart onto a new
     exit (`CHECK_RESTARTS`), then the owner, within minutes. A prompt left unanswered turned into **Add 2-Step
     Verification** and then **We couldn't verify it's you** on every new exit (2026-11-23): after that, only an exit
     Google already knows works, so stop retrying and go back to one.
  5. Nexon's **Returning to the Launcher**, the launcher's **PLAY**: the runner.

- **No LAN:** `linux/packet_redirect.sh`
  drops private, link-local, multicast and reserved IPv4 and all IPv6 but loopback in the sandbox's network, before
  anything starts; pasta's DNS forwarder (the account's gateway address; 10.0.2.3 for an identity from before 2026-12-05)
  stays. What it drops: `logs/fence_dropped.txt`. If that rule can't be set, the sandbox doesn't start. QUIC (UDP 443) is
  refused on every PC, so web pages use HTTPS over TCP.
- **The full recording** (when `~/client-server` is on the PC; `MM_NO_CS_CAPTURE=1` turns it off):
  `linux/packet_redirect.sh` also sends every TCP connection out of the sandbox through client-server's proxy first,
  which records every byte to `~/client-server/captures/sandbox-<display>-<time>.jsonl` (mode 600; its own log
  `logs/cs_proxy.log`); its connections to ports 8400-8999 then go through `packet_proxy.py` as without it.
  client-server's own capture (`game-proxy.sh`)
  can't see into the sandbox's network; this replaces it for a sandboxed game. Everything that isn't TCP (name
  lookups, ICMP) goes to `<recording>-other.pcap` (dumpcap on the sandbox's interface). client-server's
  `analysis/sandbox-keys.sh` reads the TLS keys of each new recording from its first second.
- **Hardware IDs:** a machine-id, MAC and host name of the account's own (made once, kept outside in
  `~/.config/maple-sandbox-5/`; "Identity protocol" below), the user list without real names; blank: disk, USB, Wi-Fi,
  Bluetooth serials and addresses, `/etc/fstab` (disk UUIDs), the SSH host keys, monitor EDIDs,
  the boot line; hidden: firmware variables. The PC's make, model, BIOS and board serial (DMI) are the account's own
  made-up retail board (`linux/sandbox_identity.py`), not this PC's; Wine's system UUID is the account's
  machine-id (bound at `/var/lib/dbus/machine-id` too, where Wine reads it: without it every account shows Wine's placeholder
  `deaddead-dead-dead-dead-deaddeaddead`).
  Wine's WMI without its Wine names (`linux/sandbox_wbemprox.py`, checked by the audit's `wmi`): the
  account's own patched `wbemprox.dll` is bound over Wine's inside, so the sound device is `Realtek(R) Audio`, the disk a
  retail SSD model with the account's own serial, the BIOS version `ALASKA - 1`, the manufacturer `Microsoft`,
  the CD drive an LG one. Vulkan without Mesa's software renderer (`VK_DRIVER_FILES`, passed with `--setenv`: bwrap's
  `--clearenv` drops an exported one), so the only graphics card is the real GPU (no `llvmpipe`). Outside a sandbox Wine reads
  the disk's real serial through UDisks2; inside there's no system
  bus, so it can't (checked). Still Wine's: the `Wine HID`/`USB`/`Bluetooth` bus devices in Win32_PnPEntity (from Wine's
  drivers) and the `winedevice.exe` process.
- **What NGS and the web pages see** (client-server `docs/reference/fields/tls13.md` 6): (1) the anti-cheat sends the
  gateway's MAC (`gateway_mac`), and pasta answers ARP for the gateway with the host's own by default: so `pasta -M` = the
  account's `gateway_mac` (identity.json, made once, kept, a router-like vendor prefix).
  (2) The time zone and Wine's country (`Geo` in user.reg, the NGS `geo_id`) are the live exit's ("The live exit" below), `TZ`
  in the environment and `/etc/timezone`. (3) Chrome inside gets a policy
  file (`/etc/opt/chrome/policies/managed/maple.json`): usage statistics and crash reports off, which sent the real kernel,
  Ubuntu release, GPU ids, `/home/<user>` and a minidump to Google. The audit's `net`, `tz`, `chrome` and `exit` check them.
  Not fixed: `Wine`/`DXVK` in NGS's module records (version resources of ~80 DLLs) and `system_obj.edition`, the game-window
  screenshots the anti-cheat uploads, Chrome's Linux user agent. Check after a restart: `client-server/analysis/identity-consistency.py`.
  Not hideable: a program that runs the cpuid instruction itself, the public IP.
- **A location a browser kept from another exit** (owner, 2026-11-22; `linux/sandbox_cookies.py`, the audit's `cookies`):
  OneTrust's script asks `geolocation.onetrust.com` (an answer by the request's IP), writes it into the cookie
  `OptanonConsent` (`geolocation=CA;SK`), and the browser caches the answer, so both can name this PC's real province. At every
  start, after the VPN check, `sandbox.sh` runs `sandbox_cookies.py` with
  the live exit's region (`CA;ON`, from `sandbox_exit.py`) and the sandbox's time zone: in the launcher's and Chrome's jars any
  cookie whose value says another region or another IANA zone is deleted, an OptanonConsent that can't be read too, and a
  launcher cache that holds a geolocation answer for another region is removed whole; a jar it can't clean means no start.
  Until the account has signed in once (`logs/signed_in_exits.json`), all the launcher's browser storage and iovation's cookies go
  at each start too. It adds to `STATE/exit-region.json` (`STATE`: `~/.config/maple-sandbox-N`) what the audit's `cookies` check
  needs (no jar or cache names another region, this PC's zone is in no Chrome `Preferences` or `Local State`).
- **The live exit: zone, Wine's country and the cookie region follow it** (owner, 2026-11-22; `linux/sandbox_exit.py`,
  the audit's `exit`): `vpn_netns.sh history` holds the IP and city **mystvpn says** it has, not the address the
  internet sees, so at every start, after the VPN check and before any browser or the game, `sandbox.sh` runs
  `sandbox_exit.py N`: from inside `mm<N>`, as this user (the path pasta's traffic takes; the same
  `sudo -n ip netns exec` that starts pasta), it asks `https://1.1.1.1/cdn-cgi/trace` (the exit IP and its country) and
  OneTrust's `geolocation.onetrust.com/cookieconsentpub/v1/geo/location` (`{country, state}` by the request's IP, the
  answer the launcher's page asks for itself), and the two countries must agree. The region (`CA;ON`) gives the zone and
  Wine's country (`sandbox_identity.py`'s tables; **British Columbia is America/Los_Angeles, Manitoba America/Chicago,
  Alberta and NT America/Denver**, because Wine 11.0 gives Windows an empty zone name for Vancouver, Winnipeg, Edmonton
  and Yellowknife), writes `STATE/exit-region.json` (`ip`, `country`, `state`, `region`, `zone`) and hands the region to
  the cookie cleaner. **When it can't be determined:** the exit IP not readable: the tunnel connected again once, then
  no start; only the region lookup down: the recorded region is used **only if the live exit IP is the recorded one's**,
  else no start; a country or province with no zone in the tables: no start. The start's message says which and ends
  with `sudo linux/vpn_netns.sh status N`; never UTC, never the history line. Add a new province, state or country to
  `ZONE_STATES` / `COUNTRY_ZONES` / `COUNTRY_GEO` after trying the zone in a throwaway Wine prefix
  (`TZ=<zone> wine reg query HKLM\System\CurrentControlSet\Control\TimeZoneInformation`: `StandardName` must not be
  empty). **A running game can't change its zone:** the audit's `exit` asks the live exit again (read-only, two requests
  through the tunnel) and fails when its IP or region isn't the one the sandbox started under (SKIP when it can't be
  asked). The runner and the keeper restart the sandbox by themselves when the exit moved; by hand: stop the runner,
  `DISPLAY=:N linux/sandbox.sh --stop`, start the runner again. `tests/test_sandbox_exit.py`.
- **RAM size made up, graphics name the card's own Windows name, the CPU model the real one** (owner, 2026-11-22, "Use real CPU
  name"; `linux/sandbox_hardware.py`, `linux/vk_name_layer.c`, the audit's `hw` and `gpu`): identity.json's `hw` holds them, each
  the same in every place a program inside can ask. The RAM is a made-up 15.5 to
  15.95 GiB. The graphics name is the real card's Windows name by its PCI id (`GPU_NAMES`; an id it doesn't know: no rename,
  said), because Wine names a card from its PCI id first and the ids stay real; an identity from before 2026-12-05 keeps its
  made-up `Intel(R) UHD Graphics 730` until `rehardware` (below). `hw.cpu` stays empty: every channel (the
  registry's `ProcessorNameString`, WMI's `Win32_Processor.Name`, the SMBIOS processor version string, `/proc/cpuinfo`, the
  game's CPU line, NGS's `device_obj.cpu`, the analytics' `mid2`) reports this PC's real CPU
  model. **Why the real one, on purpose:** the anti-cheat's core executes `cpuid` itself (it can't be intercepted)
  and puts a 12-bit hash of the real brand string into its hardware id (the x31 hash of the name, low 12 bits: `0xB92` for an
  `Intel(R) Core(TM) i5-14400`), so a made-up name makes every report disagree with what the core reads; and the model isn't
  unique to this PC. How, inside only: (1) Wine's
  `ntdll.so` is bound as a patched copy where the code that asks the kernel for the physical memory size returns the account's
  (GlobalMemoryStatusEx, WMI's TotalPhysicalMemory, the game's RAM line, NGS's `device_obj.ram`); its cpuid brand code is Wine's
  own; (2) `/proc/meminfo` is a copy with the same
  RAM size (a program that walks files through `Z:`); `/proc/cpuinfo` is this PC's own; (3) a Vulkan layer (`VK_INSTANCE_LAYERS`) writes the name over
  every `deviceName` (Wine's display devices, WMI's `Win32_VideoController`, DXVK's adapter, NGS's `device_obj.gpu`, the
  game's graphics line); DXVK's own `dxgi.customDeviceDesc` doesn't reach Wine's display devices. Chrome's component
  updater and field-trial hosts (`update.googleapis.com`, `clients2.google.com`, `clientservices.googleapis.com`: kernel, RAM
  size and CPU features) are named to nowhere in the sandbox's `/etc/hosts`; sign-in doesn't use them. For an experiment: clear a
  value in identity.json (`""` / `0`) and its file isn't made, or set `hw.cpu` by hand (it is left alone, unless it is the old
  made-up `13th Gen Intel(R) Core(TM) i5-13400`). Left real: the PCI ids, the CPU's family/model/stepping and flags, the logical
  CPU count, the frequency, VRAM
  sizes, and anything that runs `cpuid` itself instead of asking Wine (the anti-cheat core, and the Chromium-based launcher and
  overlay for their own crash reports). Needs `gcc` at sandbox start (for the layer); if a step fails the sandbox starts with that
  value left real and says so.
- **A board that fits this PC, a Windows user of its own** (owner, 2026-12-05;
  `linux/sandbox_identity.py`, the audit's `board` and `winuser`), for identities made since then: (1) the board, BIOS and install
  date are of the real CPU's
  generation (`cpu_era`: 6th-7th gen LGA1151 100/200-series boards, 8th-9th 300-series, 10th-11th LGA1200, 12th-14th LGA1700,
  Core Ultra 200 LGA1851; laptop and mini-PC parts, older and AMD ones have none and get the LGA1700 boards, said on stderr), and
  no install date before the board's time; (2) a Windows user name of its own (`win_user`, a first
  name; never this PC's login or another identity's here): Wine takes `C:\users\<name>`, `USERNAME` and `USERPROFILE` from `USER`,
  so `sandbox.sh` gives every program inside `USER` and `LOGNAME` and this uid's passwd line that name; the prefix's one
  profile folder, made under the PC's login name by the build's `wineboot`, is renamed with every registry path naming it (Wine
  doesn't rewrite them) at the start, only where the game has never run. Still the PC's login name: the paths
  `/home/<login>/...` (`HOME`, `WINEPREFIX`, Wine's `Z:` drive).
- **An existing account's identity made right, only on the owner's word** (owner, 2026-12-10): an account keeps its board and card
  (the same account must look like the same machine). `misfits` says
  what of it doesn't fit this PC or is missing (a board or install date not of this CPU's era, a graphics name not the card's own,
  RAM out of range, no Windows user, no LAN address), `rehardware` redoes those only (`--all`: every piece); its machine-id, MAC,
  host name and MachineGuid stay; the old file kept. Refused once the game has run in its prefix unless `--force`, which also
  renames the played profile folder (the registry's paths and the launcher's apps-settings.db download path):
  `python3 linux/sandbox_identity.py misfits ~/.config/maple-sandbox-N ACCOUNT`, then
  `python3 linux/sandbox_identity.py rehardware ~/.config/maple-sandbox-N ACCOUNT ~/.wine-nexon-N [--force]`, with the sandbox
  stopped (no wineserver of the prefix). ACCOUNT is the identity folder's name (an empty "account" field reads as "default").
  `tests/test_sandbox_hw_story.py`.
- **A LAN address of its own** (owner, 2026-12-05; the audit's `lan`): Nexon's Create Your New Account sends iovation's device
  fingerprint, made in the launcher's browser: it reads the canvas, WebGL and audio, the WebRTC addresses, cores, memory, screen
  size and fonts, none of the board, MAC, machine-id or Windows user. Error 2024/1902 is that check refusing
  (the launcher's `IOVATION_FAILED`; server code 20174). An identity made since has `lan` (an address
  in a home router's usual range, 192.168.0/1/2/50/86 or 10.0.0, and the router's .1, which is also the DNS forwarder as a home
  router is): `sandbox.sh` gives them to pasta (`-a`, `-g`, `--dns-forward`), `resolv.conf`, and `packet_redirect.sh`'s fence (its
  one accepted private address, `MM_DNS_ADDR`). An identity from before has none and
  keeps 10.0.2.15, VirtualBox's and QEMU's NAT default (`rehardware` gives one). The same on every display, by design or for want
  of a safe way: the screen size (1440x900, the owner's word), the launcher's software WebGL and canvas (`--disable-gpu`), the
  fonts, the cores (the anti-cheat reads them itself), and the browser's user agent (the launcher's own, as every player's).
- **`/sys` only the GPU and CPU:** each render node's PCI device and its drm, char-device and PCI links,
  `/sys/devices/system/cpu`, and the account's made-up board at `/sys/class/dmi/id`. Nothing else of `/sys` exists inside.
- **Uptime 1 hour**: a time namespace (`linux/packet_redirect.sh`) moves boot time and the tick count so they read
  1 hour when the sandbox starts (then they count up as usual); the wall clock is real.
- **Trackers named to nowhere** in the sandbox's `/etc/hosts` (IPv4 and IPv6): Google Analytics, Tag Manager,
  DoubleClick, Facebook (the launcher's web page loads them). `"analytics": true` in a display's config leaves Google Analytics
  and Tag Manager open. Nexon's own analytics connect by address and still go out.
- **Not inside:** the rest of the home folder (`~/.ssh`, the desktop's Chrome, `config.local.json` and its token),
  `/run/user` (D-Bus, keyring, SSH agent, audio, Wayland, the desktop's X cookie), `/tmp`, `/var`, every other process.
  No sound from the game.
- The scraper stays outside and works through the display. Process numbers inside are the sandbox's own;
  `game_io/linux.py` maps windows' `_NET_WM_PID` back.
- `xdg-open` gets the account from a file inside (`/run/maple-sandbox/google_account`), not from an environment variable:
  every program inside, the anti-cheat too, can read its
  own environment. After changing `google_account` (see "Switching accounts" below) or `wine_prefix`, restart the sandbox:
  `DISPLAY=:5 linux/sandbox.sh --stop` (ends the game too).
- Starting it ends a wineserver of the prefix running outside (two on one prefix break it).
- `nexon-launcher --update` runs inside too (`DISPLAY=:5 linux/sandbox.sh ~/MapleMarket/linux/nexon-launcher --update`):
  Nexon's updater talks to Nexon, so never with `MM_NO_SANDBOX=1`, which runs it on this PC's own address. Its last
  step, `~/.local/bin/nexon-launcher-patch`, isn't inside: run that one afterwards from a plain shell (with the
  display's `WINEPREFIX`); it only edits `app.asar` in the prefix, no network. (Not tried since this was written.)
- **Walled since 2026-11-18** (a Wine program reaches the sandbox's whole root as its `Z:` drive, so the anti-cheat can read
  whatever is there):
  - *X sockets:* only `/tmp/.X11-unix/X<this display>`: another game display runs with `-ac` (no cookie), so one account's game
    could read the other's screen and type into it. If the display's X server is started again (its window closed, the keeper
    reopened it), the sandbox goes with it at the next call: the socket inside is the old server's file.
  - */run/maple-sandbox:* only the request FIFO and the account file, not `pid` (what `sandbox.sh --stop` kills with
    `kill -9`).
  - *The repo and the desktop's programs:* of the checkout only `linux/nexon-launcher` and `linux/xdg-open`
    (other files name accounts, this PC's real time zone and
    province); of `~/.local/share/applications` only the `nxl://` handler, with a `mimeapps.list` that names only it.
    A script to run inside must be somewhere the
    sandbox shows, e.g. the display's Chrome folder.
  - */etc:* the folders that say how this PC is set up (netplan, NetworkManager, Wi-Fi, cups, ufw, openvpn, Bluetooth,
    sudoers, credstore, gdm3, and `netns`: every game display's VPN namespace by name) are empty inside; `passwd-`
    (the user list's backup, with real names) is blank like `fstab`.
  - */proc:* `boot_id` is the sandbox's own (new at each start; the PC's is the same in every sandbox and could tie accounts
    together), and the hardware lists are empty: `modules`, `partitions`,
    `diskstats`, `interrupts`, `misc`, `devices`, `key-users`, `swaps`, `bus/` (PCI ids), `asound/`, `scsi/`, `acpi/`.
    `cpuinfo` and `meminfo` stay (Wine needs them).
- **Check it:** `python3 linux/sandbox_audit.py :5` reads the running sandbox from outside (nothing runs inside) and
  prints PASS, FAIL or SKIP for each of the above, the LAN fence, the identity files and whether the VPN exit is still the one the
  sandbox started under (`exit`); `tests/test_sandbox_audit.py` tests
  the checks offline. Run it after every change to `sandbox.sh`, and after a restart.
- **Still reachable (owner's decisions, 2026-11-18):** the user name of an identity made before 2026-12-05 (the PC's own
  login, Wine's `C:\users\<login>`), the time zone (`/etc/localtime`: Wine and the game read it every few seconds; the
  sandbox's `/etc/timezone` and `TZ` are the VPN exit's), the public IP. Not tested: the clipboard (a rootful Xwayland
  is expected to share it with the desktop while its window has the focus, and `own_display.sh`'s Xwayland has no flag
  to turn that off; to test: put a marker on the desktop clipboard, click into `:5`, and ask `:5` for its clipboard).

### Sandbox tells (2026-11-24)
Reports that say "Wine on Linux" rather than "a Windows PC" (the full table: `client-server/docs/CATEGORIES.md`,
"Sandbox tells"). Handled at each sandbox start: DirectSound without a device made the game send
`Sound_DX8: DirectX 8.1 initialization failed` (C 0x194), so `sandbox.sh` binds an ALSA config whose default is a null
sink at `~/.asoundrc` inside; the registry had no `ReleaseId` (C 0x229 sent -1) and called itself
`Microsoft Windows 10`, so `sandbox_identity.put_values` sets a Windows 10 Pro 21H1's `ProductName`, `ReleaseId`,
`DisplayVersion`, `BuildLab`, `BuildLabEx` in both CurrentVersion keys; and the install date (below). Check after a
restart: no C 0x194 in the first minute, `release_id` 2009 in the exit report, and C 0x96's `InstallDate|InstallTime`
the account's own (not `1273299354|0`). Not fixable here: the anti-cheat's `system_obj` `Wine `/`11.0.wine-11.0` (ntdll
exports other Wine DLLs import by name), Wine's own file names, sizes and hashes in its module list, Wine's GnuTLS
fingerprint, and the counters Wine lacks (system CPU 0 %).

### Identity protocol: one identity per account (owner, 2026-11-16)

The rule for every made-up identifier the sandbox shows the game:

- **Each account gets its own identity**, made once (random) when that account is first used in the sandbox and kept
  for good: the machine-id, the MAC, the host name (Windows' `ComputerName` with it), the Windows machine ID
  (`MachineGuid`), the install date, the hardware above, and since 2026-12-05 the Windows user name and the LAN address. The
  account is the `google_account` the game signs in with.
- **The same account always shows the same identity**, every login and every restart, so Nexon's "new device" check
  (an emailed code the scraper can't type) doesn't fire again.
- **Two accounts never share an identity**, so these identifiers can't link them. That includes the game's own marks in
  the prefix's `user.reg` (`maple_ur`, the device stamp `maple_hf2`, `maple_hf`, `maple_te`; below).
- **Not a new identity per login**: every login would look like a new device and wait for a code.
- **Not part of an identity**: uptime (1 hour at every sandbox start, whatever the account), and Windows' `ProductId` and
  `DigitalProductId`, which stay Wine's defaults (the same on every Wine install, `wine.inf`; a made-up one would stand out).
- **The install date:** Wine's default, 2010-05-08, is the same on every Wine
  install and older than Windows 10, and the game sends it in C 0x96. Each account has its own `install_date` in identity.json (made
  once, in the range of its board's era: `INSTALL_DATES`, `INSTALL_DATES_BY_ERA`), written as
  `InstallDate` (DWORD) and an agreeing `InstallTime` (QWORD, which Wine lacks) in both
  CurrentVersion keys at each start.
- **What can't be per account** (the same real values for every account): the kernel version, the PCI ids, the CPU model and family, the
  public IP (the VPN exit's, per display).

**How:** `linux/sandbox_identity.py`, run by `linux/sandbox.sh` at each start for the account in `config.local.json`,
keeps each account's set in `~/.config/maple-sandbox-5/id/<account>/` (`identity.json`, and the `machine-id`, `mac`,
`hostname` and other files the sandbox binds or reads) and writes its `MachineGuid` and `ComputerName` into the prefix's
`system.reg` before Wine starts. `tests/test_sandbox_identity.py`.

**Switching accounts:** a display is one account's for good; a new account gets a new display (`linux/new_display.sh`), and the
sandbox refuses to start for a second one. The one exception, the owner's explicit word only (owner, 2026-12-20):
`~/.config/maple-sandbox-N/account_override.json` with `{"account": the new one, "owner": their words and date}`.

**The game's marks.** At each start `sandbox_identity.switch_markers` saves the `maple_*` values of
`[Software\\Wizet\\MapleStoryClassic]` to the folder of the account that ran last (`id/<account>/markers.json`;
`~/.config/maple-sandbox-5/marker-owner` says who that is) and, when a different account starts, puts that account's
saved set in `user.reg`, or none: a new account starts like a fresh install and the game makes its own. The registry
from before the first such change is kept as `user.reg.before-marker-split`. Marks shared before 2026-11-24 stay in
Nexon's records: this stops new links, it can't remove old ones. Check after a restart with an account switch: C 0x71's
marker and the first C 0xb9's account number in the new recording (`client-server/docs/CATEGORIES.md` A4). **Never
another account's** (owner, 2026-12-02). A prefix that holds marks while its display's state has no `marker-owner` yet
(a copy of another display's prefix) has them set aside (`foreign-marks-<time>.json` in the state folder) and the
account starts with its own set or none. A set put back leaves out every value another account on this PC has too (the
device stamp by the account number it names), and a prefix with no marks (one rebuilt from nothing,
`linux/new_display.sh --rebuild`) gets the account's own saved set back. Displays are built from nothing
(`linux/new_display.sh`, `linux/display_walls.py`; `linux/NEW_PC_SETUP.md`, part 4).

## Another display on the same PC

Built by `linux/new_display.sh` (`linux/NEW_PC_SETUP.md`, part 4): its own checkout, `config.local.json`, `wine_prefix`, Chrome
folder (its own one-time sign-in) and VPN namespace. Then:

```
cd ~/MapleMarket-6 && MM_DISPLAY=:6 linux/own_display.sh .venv/bin/python task_runner.py --mover ...
```

`linux/xdg-open` and `linux/nexon-launcher` tell the displays apart by `DISPLAY` alone.

**A buyer/seller display** (owner, 2026-11-24: the usual sandbox "for everything except the ip address"): `"vpn_netns": false`
(no VPN namespace, this PC's own address; the rest of the sandbox as on the other displays; `linux/sandbox.sh`'s header),
`"scrape_only": false`, `"money_account": true`, `"buy_live": true`, and `"accept_test_orders": true` for test orders (a machine
name ending `-test`, under 51 mesos). It runs `task_runner.py --orders-only`, the only mode that may buy
(`buyer.ORDERS_RUNNER`), and buys only its orders' offers; with the server's `buyer_patrol_on` switch there (off now), also what
the buy rule takes on its patrol (`buyer_patrol.py`). The runner builds `game_items` from the display's own game at its first
trip (`shop_reader.require_game_data`; by hand: `build_game_items.py`). Keeper:
`MM_DISPLAY=:N MM_RUNNER_ARGS=--orders-only linux/keep_runner.sh 24`.

## Keeping a runner alive: `linux/keep_runner.sh`

One runner per folder (`logs/runner.lock`: a second `task_runner.py` there exits at once). The keeper looks every minute
and starts it again when its process is gone or its crawl log is quiet for 40 minutes; with the sandbox and the display
when the Xwayland draws only black after a GPU hang, the VPN exit moved or reaches nothing, no room was read for 10
minutes, or the runner's own fix failed. Each restart is in a systemd scope of its own. It does not start it again after
a stop on purpose (`stop_now.txt`, `stop_after_pass.txt`) or for an account Nexon blocked. All its rules: the script's
header. Start the keeper in its own scope too (an out-of-memory kill stops a whole scope):

```
systemd-run --user --scope -q --unit=mm6-keeper-$(date +%H%M%S) bash -c \
  'cd ~/MapleMarket-6 && MM_DISPLAY=:6 setsid nohup linux/keep_runner.sh 12 >/dev/null 2>&1 </dev/null & disown'
```

`12` is the hours it watches; its log is `logs/keep_runner_<N>.log`.

## The owner away from the PC: `linux/remote_view.sh`

For what only the owner may type on a display, such as Nexon's "Verify Your Account" email code after a new VPN exit,
when the owner is at another PC. The display's screen is shown in a browser, served only on this PC's Tailscale
address (the owner's own devices). One-time setup on this PC: `sudo apt install x11vnc novnc python3-websockify`,
Tailscale from tailscale.com/download, then `sudo tailscale up --accept-dns=false --hostname=<PCs tab name>` with the
owner signing in. The owner's PC needs Tailscale signed in to the same account.

```
linux/remote_view.sh start 5     # prints the link, http://<tailscale IP>:6080/vnc.html?autoconnect=1&resize=scale&v=...
linux/remote_view.sh status
linux/remote_view.sh stop        # as soon as the owner is done: an open view lets a click into a running runner
```

Stop the display's runner and keeper first, so they don't press Cancel or restart under the owner. Start them again
after the owner presses PLAY.

Pasting: Ctrl+V (Cmd+V on a Mac, or Shift+Insert) on the view types the owner's own clipboard into the display, where
its cursor is: English letters, digits, symbols and new lines, up to 2,000 characters (`linux/remote_view_paste.js`).
Text pasted into noVNC's Clipboard panel (the left bar) is typed the same way. Give the owner the whole printed link: its `&v=`
is the module's version, without which a browser may show its saved copy of an older page.
It is typed because x11vnc 0.9.16 never takes the display's clipboard from noVNC on these Xwayland displays.

## Running monitor-filter's block loop on `:5`

**It can't run a scrape any more:** since 2026-11-17 the scraper refuses to run outside the sandbox (below), and the loop starts
Wine through sudo (`kf-launcher`), outside it, so its `MM_NO_SANDBOX=1` runs of `task_runner.py` stop at once.

The loop (`~/monitor-filter/relax/live_supervise.sh`) must also run inside the wrapper: from a plain shell the game opens on the
owner's desktop. `live_block.py` refuses to start without `MM_NESTED`.

```
cd ~/monitor-filter && rm -f relax/live/STOP && setsid nohup \
  ~/MapleMarket/linux/own_display.sh bash -c 'cd ~/monitor-filter && exec relax/live_supervise.sh --observe --soak 10 --no-msmon' \
  > relax/live/supervise.log 2>&1 < /dev/null &
```

- While it runs, the loop sets `launcher_command` to `relax/kf-launcher`, which starts the launcher under kfilter.
  It puts the old value back when it stops cleanly.
- **If the loop was killed** (not stopped with `relax/live/STOP`), check `config.local.json` and set
  `launcher_command` back to `/home/bob/.local/bin/nexon-launcher`. (A scrape on the sandboxed display doesn't
  read it.)
- To stop the loop cleanly:
  ```
  touch relax/live/STOP
  ```
  then send `kill -INT` to the `python3 relax/live_block.py` process.

## Checking it works

| Check | Command | Good result |
|---|---|---|
| The display is up | `xdpyinfo -display :5 >/dev/null && echo up` | `up` |
| The game is on `:5`, not the desktop | `xwininfo -root -tree -display :5 \| grep -i maplestory` | a `"MapleStory"` window |
| Nothing of the game on the desktop | `xwininfo -root -tree -display :0 \| grep -i -E "maplestory\|nexon"` | nothing |
| A process's display | `tr '\0' '\n' < /proc/<pid>/environ \| grep ^DISPLAY` | `DISPLAY=:5` |
| No popping window | `grep -c "at reset" logs/xwayland.log` (twice, minutes apart) | the number doesn't grow |
| Sign-in went to `:5` | `tail logs/xdg-open.log` | lines with `DISPLAY=:5` |
| A screenshot of the game | `DISPLAY=:5 MM_NESTED=1 .venv/bin/python -c "import shop_reader as sr, cv2; cv2.imwrite('shot.png', sr.grab(sr.find_game_window()))"` | `shot.png` shows the game |

## Rules and things that went wrong

- **Never start the scraper or the loop without `own_display.sh`.** Started from a plain shell, the launcher, the
  game and a Chrome open on the owner's desktop. **Enforced** (owner, 2026-11-17): on Linux `task_runner.py` exits at once,
  saying why, unless it runs on the game's own display (`:5`-`:19`, `MM_NESTED`) with its sandbox (`MM_SANDBOX`), and
  the client restart never opens the launcher without them (`game_io.linux.sandbox_problem`;
  `tests/test_sandbox_required.py`). `MM_NO_SANDBOX=1` is refused too.
- **Keep `-noreset`** on every nested display. Anything that opens a new top-level window on `:0` (a `wine` run or
  `xdg-open` with `DISPLAY=:0`) also pops over the owner.
- **Don't use Xephyr instead.** It has no DRI3, so the game took 30 s or more to start after PLAY and the runs gave
  up.
- **Don't click inside the `:5` window** while a run is going.
- **Don't close the `:5` window.** It ends every game inside; the keeper reopens it within 5 s.
- **The owner signs in to Google.** Agents never type passwords and never accept terms for the owner.
- **The launcher page is white:** check `linux/nexon-launcher` is the one linked and `DISPLAY` is `:5` (its flags
  only apply on `:5`-`:19`).
- **Google's page opened on the desktop:** the WineBrowser key wasn't set from `:5`, or Chrome was started with
  the desktop's `DISPLAY`. Rerun through `own_display.sh` and check `logs/xdg-open.log`.
- **The game window is cut off at the bottom:** the display was smaller than 1440 x 900.
- **The minimap is top left:** a fresh game puts it there. With `minimap_pinned` the scraper drags it to the bottom
  right on its first channel.
- **The game's window closed but MapleStory.exe kept running** (after a login-server cut; the launcher's PLAY then only
  spins): the client restart
  ends such a leftover game before PLAY. If the launch still fails all its tries, it restarts everything (the sandbox
  and the display) and tries once more, then alerts.
- **The connection drops again and again:** more than 3 drops in a row (each within 10 min of the one before) and the
  runner restarts everything: the game and launcher closed, the sandbox (and its recorders) and the display restarted,
  then the sign-in and PLAY (`login.drop_in_a_row`; owner, 2026-11-17).
- **Login waits at "Connecting to server":** normal after a game was ended outright. The server holds the old
  session for a short while; the scraper waits.
