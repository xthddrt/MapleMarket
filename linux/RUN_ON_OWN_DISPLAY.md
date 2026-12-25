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
  with Google", and the runner picks that account in "Choose an account". Only the owner types its password, if a sign-in is
  ever needed again.
- **Files git doesn't hold:** each display's `config.local.json` is its own file (mode 600: the PC config's keys, then its
  name, account and prefix), never a link to another checkout's; its `.venv` is a link to the PC's.
- `setup_own_display.sh` also catches a config whose `launcher_command` doesn't end in `nexon-launcher` (a killed block loop
  once left monitor-filter's `kf-launcher` there).

The sections below were written on the first PC, display `:5` in `~/MapleMarket` with `~/.wine-nexon` and
`~/.config/google-chrome-maple`; on a display built since 2026-12-03 read `~/MapleMarket-N`, `~/.wine-nexon-N` and
`~/.config/google-chrome-maple-N` (`:5`: no `-5` on the Chrome folder).

## What it looks like

- The owner's desktop is a GNOME **Wayland** session (display `:0` is the desktop's own Xwayland).
- A second, separate X server runs as a normal window on that desktop: **"Xwayland on :5"**, 1440 x 900.
- The game, the launcher and a dedicated Chrome all open *inside* that window, on display `:5`.
- The scraper talks only to `:5`. A window over it on the desktop does not stop it.
- A second scraper on the same PC uses `:6` the same way (its own checkout, prefix and Chrome folder).

## The pieces (all in this repo)

| File | What it does |
|---|---|
| `linux/own_display.sh` | Starts `:5` if it isn't up, keeps it up, points Wine's browser at `linux/xdg-open`, sets the environment, then runs the command you give it. **Always start runs through this.** |
| `linux/nexon-launcher` | Starts the Nexon launcher under Wine. On `:5` it adds flags so the launcher page draws (no GPU, no occlusion check). `~/.local/bin/nexon-launcher` is a link to it. |
| `linux/sandbox.sh` | Walls in the display's Wine (launcher, game, anti-cheat) and the sign-in Chrome: one bubblewrap sandbox per display, kept up. See "The sandbox" below. |
| `linux/xdg-open` | Wine's browser inside the game's prefix. On `:5`-`:9`, web pages (Google's sign-in) open in that display's own Chrome. Anywhere else it calls the real `xdg-open`. |
| `game_io/linux.py` | The scraper's X11 input and screenshots. With `MM_NESTED=1` it takes the focus back when the desktop steals it and raises windows itself (there is no window manager on `:5`). |
| `room_mover.py` | With `"minimap_pinned": true`, drags the in-game minimap to the bottom right whenever it sees it elsewhere. |

## Requirements (this PC)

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
  | `launcher_command` | `"/home/bob/.local/bin/nexon-launcher"` (monitor-filter's loop swaps this to `relax/kf-launcher` while it runs, and puts it back) |
  | `google_account` | the Google account the sign-in picks in "Choose an account" |
  | `minimap_pinned` | `true` (keep the minimap open, bottom right) |
  | `scrape_only` | `true` on this PC |

## One-time setup: sign the display's Chrome in

The launcher's "Continue with Google" opens Google's page in a Chrome that belongs to `:5`
(`~/.config/google-chrome-maple`, profile "Profile 2"). That Chrome has to be signed in to `google_account` once,
**by the owner, by hand**. Agents never type passwords.

1. Start the display on its own:
   ```
   cd ~/MapleMarket && linux/own_display.sh true
   ```
   This opens the "Xwayland on :5" window and returns. The display stays up.
2. Open that Chrome inside it:
   ```
   DISPLAY=:5 google-chrome --ozone-platform=x11 --user-data-dir="$HOME/.config/google-chrome-maple" --profile-directory="Profile 2" https://accounts.google.com
   ```
3. The owner signs in, in that window, then closes Chrome.

Do **not** copy a signed-in Chrome profile into that folder instead. Google signs the copy out and blocks new
sign-ins for hours (seen 2026-11-12).

## Running the scraper on `:5`

```
cd ~/MapleMarket
linux/own_display.sh .venv/bin/python task_runner.py --mover --channel 1-40 --next oldest --repeat
```

What `own_display.sh` does, in order:

1. **Starts the display** if `xdpyinfo -display :5` fails:
   ```
   WAYLAND_DISPLAY=wayland-0 setsid Xwayland :5 -geometry 1440x900 -decorate -ac -noreset
   ```
   - `-geometry 1440x900`: leaves room around the 1366 x 768 game window wherever Wine puts it.
   - `-decorate`: a normal desktop window with a title bar.
   - `-ac`: no X cookie; the socket is local only.
   - **`-noreset` is essential.** Without it the server resets every time its last client disconnects (between
     games, after every `xdpyinfo`), and each reset makes a new desktop window that GNOME raises over the owner's
     work. That was the "Xwayland keeps popping up" problem.
   - `setsid`: the display outlives the command, so restarts of the game don't touch it.
   - Its output goes to `logs/xwayland.log`.
2. **Keeps it up.** A small loop checks every 5 s and reopens `:5` if its window was closed (that would end every
   game inside it). It writes `"... :5 was gone: opened again"` to `logs/xwayland.log`.
3. **Points Wine's browser at `linux/xdg-open`**, run *on* `:5` so the prefix's background programs start there,
   not on the desktop:
   ```
   DISPLAY=:5 WINEPREFIX=~/.wine-nexon wine reg add 'HKCU\Software\Wine\WineBrowser' /v Browsers /d "$HOME/MapleMarket/linux/xdg-open,xdg-open" /f
   ```
4. **Sets the environment** for the command:
   - `DISPLAY=:5`
   - `MM_NESTED=1`
   - `MM_CHROME_DIR=~/.config/google-chrome-maple`
   - `MM_RESTART_GUARD_MIN=5`
   - It also **unsets `WAYLAND_DISPLAY`**, so Wine and the scraper don't treat the desktop as theirs.
5. **Runs your command.** When it ends, the keeper loop stops; the display stays.

During a run:

- The scraper's client restart (`account_recover_mac.py`) runs the sandbox's own `linux/nexon-launcher`, through the
  sandbox, whatever `launcher_command` says (since 2026-11-22: a value left on another launcher, or none, started
  the launcher and the game outside the sandbox). On `:5`, `linux/nexon-launcher`
  adds `--disable-gpu --disable-features=CalculateNativeWinOcclusion --disable-backgrounding-occluded-windows
  --disable-renderer-backgrounding`. Without these the launcher page stayed white until a real click.
- "Continue with Google" calls Wine's browser, which is `linux/xdg-open`. On `:5` it opens the sign-in in the `:5`
  Chrome, and the scraper picks `google_account` in "Choose an account". Every call is logged to `logs/xdg-open.log`
  with its `DISPLAY`.
- The game draws with the GPU (Vulkan through DRI3) inside `:5`.

## The sandbox

Owner, 2026-11-16: programs in the game's display must not reach anything outside it. `own_display.sh` sets
`MM_SANDBOX=linux/sandbox.sh`; `linux/nexon-launcher`, its `wine reg add` and the scraper's sign-in Chrome then run
inside one bubblewrap sandbox per display (started on first use, kept up like the display; `logs/sandbox-5.log`).

- **Inside:** this display's X socket and no other, the Wine prefix, the display's Chrome folder, the repo's `linux/`
  (read-only) and `logs/xdg-open.log`, the desktop's `nxl://` handler files (read-only), `/usr` `/etc` `/sys` read-only,
  `/opt` with Wine and Chrome only, the GPU, and the internet only, through pasta (package `passt`): its own interface,
  address (10.0.2.15 for an identity from before 2026-12-05, else its own, below) and MAC; no route to this PC's localhost services, no abstract sockets outside.
- **Its own residential VPN, required** (owner, 2026-11-21: each runner its own; "it needs vpn"): the sandbox's
  network lives in the namespace `mm<display>` of `linux/vpn_netns.sh`, with its own Mysterium tunnel (Linux CLI
  `mystvpn`, its own sign-in in `/root/mystvpn-mm<display>`). Its programs can send only through that tunnel (kill
  switch); no connected tunnel, no sandbox. Each tunnel's exit IP is unique among this PC's tunnels (`connect` tries
  again, else disconnects): two tunnels of one account on one exit node shared a session, and ending one took the
  other down (2026-11-21). The game learns its public IP at start, so restart it after a tunnel changes. `connect`
  first resumes the saved Mysterium connection (same IP, also after a drop or a reboot; `disconnect`/`down` end it),
  and only then asks for a new one; with no country it goes where the last IP was, and `linux/sandbox.sh` runs that
  itself when the tunnel is down (2026-11-22). Once per display, then again after a reboot or a Wi-Fi change (`up`,
  `connect`):

      sudo linux/vpn_netns.sh up 5                  # the namespace
      sudo linux/vpn_netns.sh auth 5                # once: approve the printed link in a browser
      sudo linux/vpn_netns.sh connect 5 CA calgary  # country, optional city (mystvpn cities --country CA)
      sudo linux/vpn_netns.sh status 5              # the IP seen from inside
      sudo linux/vpn_netns.sh history 5             # the exit IPs this display's sandbox has run under, newest first

  **A new exit IP means the owner signs in** (owner, 2026-11-23: "with each new vpn ip address used per account i need to fully
  sign in for the account. so you need to flag it and prompt me to sign in wait for that then restart scraper"): Google asks to
  verify the account on an address it hasn't seen. `account_recover_mac` keeps each account's signed-in exits in
  `logs/signed_in_exits.json` (the exit as the internet sees it: `vpn_netns.sh status`, "seen from inside"). When the game has to
  be started on an exit not in it, the runner opens the launcher once, goes as far as it can by itself (Continue with Google, the
  account), raises the alert `new_vpn_exit` (the log and a desktop notification, again every 10 minutes) and waits up to 2 hours
  for the launcher's PLAY without quitting the launcher under the owner; then it plays, records the exit and scrapes. An exit can
  change by itself: on 2026-11-23 at 15:52 mm5's residential exit went from 68.147.125.83 to 24.64.249.97 with the tunnel up
  (mystvpn kept saying the old one), the game's connection died, and the runner restarted it; mystvpn can't ask for an IP (its
  0.3.2 API takes only country, city, IP type and reset_connection).

  **What Google asks on a new exit, and who does each step** (recorded on :5, :6 and :7 on 2026-11-23,
  `captures/verify/` in each checkout). Only some accounts are asked; `ewfcweaf@gmail.com` (:7) on new exits in Montreal
  and Ottawa was asked only for the address and password:
  1. Launcher, **Continue with Google**; Chrome's **Choose an account**, the account: the runner.
  2. **Sign in / Email or phone** (Google forgot the account): the field, the address in Chrome's suggestion under it,
     **Next**: the runner (`sign_in_with_google`, `tests/test_google_address_page.py`).
  3. **Welcome / Enter your password**: the owner types it. Agents never type a password.
  4. Any **Verify it's you** (a phone prompt with a number to tap, a code to a recovery phone): the owner, within
     minutes. A prompt left unanswered turned into **Add 2-Step Verification** and then **We couldn't verify it's you**
     for remathrepa on every new exit (2026-11-23 20:19-20:21): after that, only an exit Google already knows works, so
     stop retrying and go back to one.
  5. Nexon's **Returning to the Launcher**, the launcher's **PLAY**: the runner (it waits up to 2 h for PLAY, then
     records the exit in `logs/signed_in_exits.json`).

  **Restarting the display, the sandbox or the game keeps the tunnel and its IP**; only `connect` (after a reboot, a
  Wi-Fi change or by hand) asks Mysterium for a new exit, and `mystvpn` cannot ask for a particular IP (only country and
  city; `refresh` went to Germany). So each sandbox start (`check`) notes its exit IP in `/root/mystvpn-mm<display>/exit-history`,
  and `connect` connects again until an IP of that history comes up: the newest at any try, an older one from the 3rd try
  on, 8 tries (5 without a history), then any unique IP (owner, 2026-11-21: "save what the last residential vpn was
  for an account and try that first"). A city's pool is small (Ottawa gave 174.115... twice in three connects).

- **No LAN** (2026-11-16: the router's web page and a printer were reachable from inside): `linux/packet_redirect.sh`
  drops private, link-local, multicast and reserved IPv4 and all IPv6 but loopback in the sandbox's network, before
  anything starts; pasta's DNS forwarder (10.0.2.3) stays. If that rule can't be set, the sandbox doesn't start.
- **The full recording** (2026-11-16, when `~/client-server` is on the PC; `MM_NO_CS_CAPTURE=1` turns it off):
  `linux/packet_redirect.sh` also sends every TCP connection out of the sandbox through client-server's proxy first,
  which records every byte to `~/client-server/captures/sandbox-<display>-<time>.jsonl` (mode 600; its own log
  `logs/cs_proxy.log`); its connections to ports 8400-8999 then go through `packet_proxy.py` as before. QUIC (UDP 443)
  is refused, so web pages use HTTPS over TCP and are recorded too. client-server's own capture (`game-proxy.sh`)
  can't see into the sandbox's network; this replaces it for a sandboxed game. Everything that isn't TCP (name
  lookups, ICMP) goes to `<recording>-other.pcap` (dumpcap on the sandbox's interface). client-server's
  `analysis/sandbox-keys.sh` reads the TLS keys of each new recording from its first second.
- **Hardware IDs:** a machine-id and MAC of its own (made once, kept outside in `~/.config/maple-sandbox-5/`), hostname
  `maple`, the user list without real names; blank: disk, USB, Wi-Fi, Bluetooth serials and addresses, `/etc/fstab`
  (disk UUIDs), the SSH host keys, monitor EDIDs,
  the boot line; hidden: firmware variables. The PC's make, model, BIOS and board serial (DMI) are the account's own
  made-up retail board (2026-11-21; `linux/sandbox_identity.py`), not this PC's; Wine's system UUID is the account's
  machine-id (bound at `/var/lib/dbus/machine-id` too, where Wine reads it; until 2026-11-22 it wasn't, and every
  account's WMI UUID was Wine's placeholder `deaddead-dead-dead-dead-deaddeaddead`, hashed into the analytics `mid2`).
  Wine's WMI without its Wine names (2026-11-22; `linux/sandbox_wbemprox.py`, checked by the audit's `wmi`): the
  account's own patched `wbemprox.dll` is bound over Wine's inside, so the sound device is `Realtek(R) Audio` (the
  analytics sent `Wine Audio Device` in plain text), the disk a retail SSD model with the account's own serial (was
  `Wine Disk Drive` / `WINEHDISK`), the BIOS version `ALASKA - 1`, the manufacturer `Microsoft` (was `The Wine Project`),
  the CD drive an LG one. Vulkan without Mesa's software renderer (`VK_DRIVER_FILES`, passed with `--setenv`: the first
  version exported it before bwrap's `--clearenv`, which dropped it, so `llvmpipe` stayed listed until the fix of 2026-11-22
  noon), so the only graphics card is the real GPU (no `llvmpipe`). Outside a sandbox Wine reads the disk's real serial through UDisks2; inside there's no system
  bus, so it can't (checked). Still Wine's: the `Wine HID`/`USB`/`Bluetooth` bus devices in Win32_PnPEntity (from Wine's
  drivers) and the `winedevice.exe` process.
- **What NGS and the web pages saw, fixed 2026-11-22** (client-server `docs/reference/fields/tls13.md` 6): (1) the anti-cheat's
  `gateway_mac` was this PC's real Wi-Fi MAC in the 3 runs before the VPN network (pasta answers ARP for the gateway with its
  own source MAC, which defaults to the host's route interface; verified: without `-M` the guest sees `00:72:ee:..`), and a
  random one after: now `pasta -M` = the account's `gateway_mac` (identity.json, made once, kept, a router-like vendor prefix).
  (2) The time zone: this PC's `America/Regina` went to the launcher's web beacon and Chrome. Now the VPN exit sets it (its **live**
  location since 2026-11-22, see "The live exit" below; before that the history's city): `TZ` in the environment and `/etc/timezone`; Wine's country (`Geo` in user.reg,
  the NGS `geo_id`) follows the exit's country (was Wine's default US next to a Canadian IP). (3) Chrome inside gets a policy
  file (`/etc/opt/chrome/policies/managed/maple.json`): usage statistics and crash reports off, which sent the real kernel,
  Ubuntu release, GPU ids, `/home/<user>` and a minidump to Google. The audit has `net` (no MAC of this PC's), `tz`, `chrome` and, since the live exit, `exit`.
  Not fixed: `Wine`/`DXVK` in NGS's module records (version resources of ~80 DLLs) and `system_obj.edition`, the game-window
  screenshots the anti-cheat uploads, Chrome's Linux user agent. Check after a restart: `client-server/analysis/identity-consistency.py`.
  Not hideable: a program that runs the cpuid instruction itself, the public IP.
- **A location a browser kept from before the VPN (2026-11-22, owner: "fix the optanonconsent issue. make sure it doesnt happen again in the future";
  `linux/sandbox_cookies.py`, the audit's `cookies`)**: the launcher's and Chrome's OneTrust cookie `OptanonConsent` held `geolocation=CA;SK`, this PC's
  province, while the sandbox says Ontario. OneTrust's script asks `geolocation.onetrust.com` (an answer by the request's IP, `{"country","state"}`), writes it
  into that cookie, and the browser caches the answer: the launcher's cache held the one from 2026-11-04 (this PC's own address) and served it without asking
  again; Chrome's jar had it too. Nothing comes from the browser itself. At every start, after the VPN check, `sandbox.sh` runs `sandbox_cookies.py` with the
  the live exit's region (`CA;ON`, from `sandbox_exit.py`) and the sandbox's time zone: in both jars any cookie whose value says another region (`geolocation=` not the exit's) or another IANA zone is deleted, an OptanonConsent that can't be read (Chrome's encrypted value) too, and a launcher cache that holds
  a geolocation answer for another region is removed whole; a jar it can't clean means no start. The exit's region is never unknown (no region, no start).
  It adds to `STATE/exit-region.json` what the audit's `cookies` check needs (no jar or cache names another region, this PC's zone is in no Chrome `Preferences` or
  `Local State`). A sandbox that is already running keeps its old jar until its next start (`:5` included): then the start cleans it.
- **The live exit: zone, Wine's country and the cookie region follow it (2026-11-22, owner: "fix the region and time zone to follow the live exit";
  `linux/sandbox_exit.py`, the audit's `exit`)**: until then they came from the newest line of `vpn_netns.sh history`, which is the IP and city
  **mystvpn says** it has (`mystvpn status`), not the address the internet sees: `mm6` said Ottawa `174.115.x.x` for 19 hours while Cloudflare and
  Nexon's analytics saw `38.135.x.x` (also `mm5`: Calgary `75.158.x.x` said, `68.145.x.x` seen), so the zone agreed with the real exit by luck, and
  `connect`'s "same IP as last time" and "unique among the tunnels" compare the said IPs, not the seen ones. Now at every start, after the VPN check and
  before any browser or the game, `sandbox.sh` runs `sandbox_exit.py N`: from inside `mm<N>`, as this user (the path pasta's traffic takes; the same
  `sudo -n ip netns exec` that starts pasta, no new sudo), it asks `https://1.1.1.1/cdn-cgi/trace` (the exit IP and its country; 1.1.1.1 is the
  namespace's DNS server already) and OneTrust's `geolocation.onetrust.com/cookieconsentpub/v1/geo/location` (`{country, state}` by the request's IP,
  the answer the launcher's page asks for itself; no new destination for the account), and the two countries must agree. The region (`CA;ON`)
  gives the zone and Wine's country (`sandbox_identity.py`: Ontario/Quebec/Nunavut America/Toronto, Alberta/NT America/Denver, **British Columbia
  America/Los_Angeles, Manitoba America/Chicago** (Wine gives Windows an empty zone name for Vancouver, Winnipeg, Edmonton, Yellowknife: tested on a throwaway prefix, Wine 11.0), Saskatchewan
  America/Regina, NS/NB/PE America/Halifax, Newfoundland America/St_Johns, Yukon America/Whitehorse; US states; GB, DE), writes
  `STATE/exit-region.json` (`ip`, `country`, `state`, `region`, `zone`) and hands the region to the cookie cleaner. **When it can't be determined:** the
  exit IP not readable: no start; only the region lookup down: the recorded region is used **only if the live exit IP is the recorded one's**, else no
  start; a country or province with no zone in the tables: no start. The start's message says which and ends with
  `sudo linux/vpn_netns.sh status N`; never UTC, never the history line. Add a new province, state or country to `ZONE_STATES` / `COUNTRY_ZONES` /
  `COUNTRY_GEO` after trying the zone in a throwaway Wine prefix (`TZ=<zone> wine reg query HKLM\System\CurrentControlSet\Control\TimeZoneInformation`:
  `StandardName` must not be empty). **A running game can't change its zone:** the audit's `exit` asks the live exit again (read-only, two requests
  through the tunnel) and fails when its IP or region isn't the one the sandbox started under (SKIP when it can't be asked). On a FAIL the keeper or
  the owner restarts that display's sandbox: stop the runner, `DISPLAY=:N linux/sandbox.sh --stop`, start the runner again; there is no automatic
  restart. `tests/test_sandbox_exit.py`.
- **Graphics name and RAM size made up, the CPU model the real one (2026-11-22, owner: "can we not also sandbox cpu model, graphics
  name and 15GB of RAM?", then "Use real CPU name"; `linux/sandbox_hardware.py`, `linux/vk_name_layer.c`, the audit's `hw`)**: each
  account has one made-up graphics name and RAM size (identity.json `hw`: `Intel(R) UHD Graphics 730`, a RAM size of 15.5 to
  15.95 GiB), the same in every place a program inside can ask; `hw.cpu` stays empty and the sandbox reports this PC's real CPU
  model (`Intel(R) Core(TM) i5-14400` here) everywhere, again the same in every channel (the registry's `ProcessorNameString`,
  WMI's `Win32_Processor.Name`, the SMBIOS processor version string, `/proc/cpuinfo`, the game's CPU line, NGS's `device_obj.cpu`,
  the analytics' `mid2`). **Why the real one, on purpose:** the anti-cheat's core executes `cpuid` itself (it can't be intercepted)
  and puts a 12-bit hash of the real brand string into its hardware id (the x31 hash of the name, low 12 bits: `0xB92` for this CPU;
  the made-up `13th Gen ... i5-13400` hashed to `0xB6D`), so a made-up name made every report disagree with what the core reads. The real model isn't unique to this PC (every i5-14400 says the same), so a made-up name hid
  nothing and consistency is worth more. Wine reads the RAM from `sysinfo()` and the card's name from Vulkan, so inside only: (1) Wine's
  `ntdll.so` is bound as a patched copy where the code that asks the kernel for the physical memory size returns the account's
  (GlobalMemoryStatusEx, WMI's TotalPhysicalMemory, the game's RAM line, NGS's `device_obj.ram`: it rounds GiB, so a made-up 15.5
  to 15.95 GiB reads `16` where this PC's 15.31 read `15`); its cpuid brand code is Wine's own; (2) `/proc/meminfo` is a copy with the same
  RAM size (a program that walks files through `Z:`); `/proc/cpuinfo` is this PC's own; (3) a Vulkan layer (`VK_INSTANCE_LAYERS`) writes the name over
  every `deviceName` (Wine's display devices, WMI's `Win32_VideoController`, DXVK's adapter, NGS's `device_obj.gpu`, the
  game's graphics line). DXVK's own `dxgi.customDeviceDesc` doesn't reach Wine's display devices (tested). Chrome's component
  updater and field-trial hosts (`update.googleapis.com`, `clients2.google.com`, `clientservices.googleapis.com`: kernel, RAM
  size and CPU features) are named to nowhere in the sandbox's `/etc/hosts`; sign-in doesn't use them. The values come from the
  identity: clear one in identity.json (`""` / `0`) and its file isn't made (a file from an earlier start is removed), which is
  how the hwid experiments of 2026-11-22 were run (E7/E7b: all names empty, the original behaviour). `sandbox_identity.py` migrated
  the made-up CPU out of the existing identities once (an identity whose `hw.cpu` is the made-up `13th Gen Intel(R) Core(TM) i5-13400`
  gets `""` at its next start, `:5`'s included; its graphics name and RAM size stay) and new identities get none; a name set by hand
  for an experiment is left alone. The hardware id's group 5 low 12 bits now equal the hash of the CPU name the report carries (the
  audit's `hw` requires `/proc/cpuinfo`'s model name to be this PC's and Wine's cpuid brand code untouched). Left real: the PCI ids
  (`8086:a782`, the same as a real UHD 730), the CPU's family/model/stepping and flags, the logical CPU count, the frequency, VRAM
  sizes, and anything that runs `cpuid` itself instead of asking Wine (the anti-cheat core, and the Chromium-based launcher and
  overlay for their own crash reports). Needs `gcc` at sandbox start (for the layer); if a step fails the sandbox starts with that
  value left real and says so.
- **Hardware that fits this PC, a Windows user of its own (2026-12-05; owner: "investigate if the sandbox can be a little more
  comprehensive regarding the non-private identities", HOME-2's review, "implement the agreed on work from home2", "i want to adjust
  the own windows username a new one. that should be in the sandbox"; `linux/sandbox_identity.py`, the audit's `gpu`, `board` and
  `winuser`)**: the bullet above was written on one i5-14400 PC (its iGPU the A782, a real UHD 730), and every PC made the same
  story: three LGA1700 B760 boards and "Intel(R) UHD Graphics 730". On mini-5 (an i5-6600T, HD Graphics 530, PCI `8086:1912`) the
  game was told a 2024 B760 board next to a 2015 Skylake CPU and the Skylake card's own PCI id, and Wine's registry said
  "HD Graphics 530" all along: Wine names a card from its PCI id first (`win32u.so` holds the table), and the Vulkan layer renames
  only `deviceName`, never the ids. HOME-2 (Arrow Lake, `8086:7D67`) saw the made-up name in its registry only because Wine has no
  name for so new an id, still next to the Arrow Lake id. Since then, for identities made from now on (an existing account keeps
  its board and card: the same account must look like the same machine): (1) the board, BIOS and install date are of the real CPU's
  generation (`cpu_era`: 6th-7th gen LGA1151 100/200-series boards, 8th-9th 300-series, 10th-11th LGA1200, 12th-14th LGA1700,
  Core Ultra 200 LGA1851; laptop and mini-PC parts, older and AMD ones have none and get the LGA1700 boards, said on stderr), and
  no install date before the board's time; (2) the graphics name is the real card's own Windows name by its PCI id (`GPU_NAMES`;
  an id it doesn't know: no rename, said), so the name, Vulkan's ids, DXGI, WMI and Wine's registry all agree; the card model isn't
  unique to a PC, the board serial, MACs, machine-id and MachineGuid are; (3) a Windows user name of its own (`win_user`, a first
  name; never this PC's login or another identity's here): Wine takes `C:\users\<name>`, `USERNAME` and `USERPROFILE` from `USER`
  (tested), so `sandbox.sh` gives every program inside `USER` and `LOGNAME` and this uid's passwd line that name; the prefix's one
  profile folder, made under the PC's login name by the build's `wineboot`, is renamed with every registry path naming it (Wine
  doesn't rewrite them: tested) at the start, only where the game has never run. Still the PC's login name: the paths
  `/home/<login>/...` (`HOME`, `WINEPREFIX`, Wine's `Z:` drive). An existing account made right, only on the owner's word
  (owner, 2026-12-10: "make sure all wayland sandbox are unique and different from each other but consistent"): `misfits` says
  what of it doesn't fit this PC or is missing (a board or install date not of this CPU's era, a graphics name not the card's own,
  RAM out of range, no Windows user, no LAN address), `rehardware` redoes those only (`--all`: every piece); its machine-id, MAC,
  host name and MachineGuid stay; the old file kept. Refused once the game has run in its prefix unless `--force`, which also
  renames the played profile folder (the registry's paths and the launcher's apps-settings.db download path; nothing else in a
  profile names it, checked on four played prefixes 2026-12-10):
  `python3 linux/sandbox_identity.py misfits ~/.config/maple-sandbox-N ACCOUNT`, then
  `python3 linux/sandbox_identity.py rehardware ~/.config/maple-sandbox-N ACCOUNT ~/.wine-nexon-N [--force]`, with the sandbox
  stopped (no wineserver of the prefix). ACCOUNT is the identity folder's name (an empty "account" field reads as "default").
  `tests/test_sandbox_hw_story.py`.
  **A LAN address of its own (2026-12-05; owner: "iovation can this be adjusted for each wayland sandbox to be
  unique?", "Yes, build it")**: Nexon's Create Your New Account sends iovation's device fingerprint, made in the launcher's browser (not
  in the game): it reads the canvas, WebGL and audio, the WebRTC addresses, cores, memory, screen size and fonts, none of the board,
  MAC, machine-id or Windows user, and every display here read the same: 1440x900 and pasta's 10.0.2.15 (VirtualBox's and QEMU's NAT
  default), the launcher drawn in software (`--disable-gpu`), the same fonts and Electron. Error 2024/1902 is that check refusing
  (the launcher's `IOVATION_FAILED`; server code 20174). A new identity now has `lan` (an address
  in a home router's usual range, 192.168.0/1/2/50/86 or 10.0.0, and the router's .1, which is also the DNS forwarder as a home
  router is): `sandbox.sh` gives them to pasta (`-a`, `-g`, `--dns-forward`), `resolv.conf`, and `packet_redirect.sh`'s fence (its
  one accepted private address, `MM_DNS_ADDR`; the rest of the LAN ranges stay dropped). An identity from before has none and
  keeps 10.0.2.15 (`rehardware` gives one). The audit's `lan` compares it with the sandbox's eth0 address. The screen size of its
  own (one of 1440x900 to 1920x1080, set with `xrandr -s` at each sandbox start, and the X server started at it) was reverted the
  same day on the owner's word ("revert ... wayland window sizing thing"): every display is 1440x900 again; an identity made in
  between keeps a `screen` nothing reads. Not changed, by design or for want of a safe way: the launcher's software WebGL and canvas, the fonts,
  the cores (the anti-cheat reads them itself), and the browser's user agent (the launcher's own, as every player's).
- **`/sys` only the GPU and CPU** (2026-11-16, after monitor-filter's audit saw ~4,650 reads of USB vendor/product ids,
  the ACPI tree, input, sound and disk models): each render node's PCI device and its drm, char-device and PCI links,
  `/sys/devices/system/cpu`, and the account's made-up board at `/sys/class/dmi/id`. Nothing else of `/sys` exists inside.
- **Uptime 1 hour**: a time namespace (`linux/packet_redirect.sh`) moves boot time and the tick count so they read
  1 hour when the sandbox starts (then they count up as usual); the wall clock is real.
- **Trackers named to nowhere** in the sandbox's `/etc/hosts` (IPv4 and IPv6): Google Analytics, Tag Manager,
  DoubleClick, Facebook (the launcher's web page loads them). Nexon's own analytics connect by address and still go out.
- **Not inside:** the rest of the home folder (`~/.ssh`, the desktop's Chrome, `config.local.json` and its token),
  `/run/user` (D-Bus, keyring, SSH agent, audio, Wayland, the desktop's X cookie), `/tmp`, `/var`, every other process.
  No sound from the game.
- The scraper stays outside and works through the display as before. Process numbers inside are the sandbox's own;
  `game_io/linux.py` maps windows' `_NET_WM_PID` back.
- `xdg-open` gets the account from a file inside (`/run/maple-sandbox/google_account`; the sandbox has no
  `config.local.json`), no longer from an environment variable: every program inside, the anti-cheat too, can read its
  own environment. After changing `google_account` or `wine_prefix`, restart the sandbox:
  `DISPLAY=:5 linux/sandbox.sh --stop` (ends the game too).
- Starting it ends a wineserver of the prefix running outside (two on one prefix break it).
- **monitor-filter's block loop** starts Wine through sudo (`kf-launcher`), outside the sandbox. Since 2026-11-17 the
  scraper refuses to run that way (below), so the loop's `MM_NO_SANDBOX=1` runs of `task_runner.py` stop at once.
- `nexon-launcher --update` runs inside too (`DISPLAY=:5 linux/sandbox.sh ~/MapleMarket/linux/nexon-launcher --update`):
  Nexon's updater talks to Nexon, so never with `MM_NO_SANDBOX=1`, which runs it on this PC's own address. Its last
  step, `~/.local/bin/nexon-launcher-patch`, isn't inside: run that one afterwards from a plain shell (with the
  display's `WINEPREFIX`); it only edits `app.asar` in the prefix, no network. (Not tried since this was written.)
- **Walled since 2026-11-18** (owner: "see if we are properly blocking all NGS communications with outside programs and
  files and information"; a Wine program reaches the sandbox's whole root as its `Z:` drive, so each of these was
  reachable by the anti-cheat, not only by Linux programs):
  - *X sockets:* only `/tmp/.X11-unix/X<this display>` goes inside. Before, the whole folder did: the desktop's `X0`
    (cookie, refused), gnome-shell's `X1` (a connection to it was accepted and then hung) and another game display
    (`:6`, started with `-ac`: no cookie at all, so one account's game could have read the other's screen and windows
    and typed into them). If the display's X server is started again (its window closed, the keeper reopened it), the
    sandbox goes with it at the next call: the socket inside is the old server's file. (A sandbox from before this
    check is left alone until its next restart.)
  - */run/maple-sandbox:* only the request FIFO. Before, the folder with `pid` (what `sandbox.sh --stop` kills with
    `kill -9`) was writable from inside.
  - */opt:* Wine and Chrome only (it listed the other programs installed here).
  - *The repo and the desktop's programs (2026-11-22):* of the checkout only `linux/nexon-launcher` and `linux/xdg-open`
    (all of `linux/` went inside: `sandbox.sh` names both accounts, other files this PC's real time zone and
    province); of `~/.local/share/applications` only the `nxl://` handler, with a `mimeapps.list` that names only it
    (the desktop's other programs and its default ones were listed). A script to run inside must be somewhere the
    sandbox shows, e.g. the display's Chrome folder.
  - */etc:* the folders that say how this PC is set up (netplan, NetworkManager, Wi-Fi, cups, ufw, openvpn, Bluetooth,
    sudoers, credstore, gdm3, and `netns`: every game display's VPN namespace by name) are empty inside; `passwd-`
    (the user list's backup, with real names) is blank like `fstab`.
  - */proc:* `boot_id` is the sandbox's own (new at each start, like its uptime; the PC's is one number for the whole
    boot, the same in every sandbox: it could tie accounts together), and the hardware lists are empty: `modules`, `partitions`,
    `diskstats`, `interrupts`, `misc`, `devices`, `key-users`, `swaps`, `bus/` (PCI ids), `asound/`, `scsi/`, `acpi/`.
    A 200 s trace of the running game and anti-cheat opened none of them; `cpuinfo` and `meminfo` stay (Wine needs them).
  - *Environment:* no `MM_GOOGLE_ACCOUNT` (above).
- **Check it:** `python3 linux/sandbox_audit.py :5` reads the running sandbox from outside (nothing runs inside) and
  prints PASS or FAIL for each of the above, the LAN fence, the identity files and whether the VPN exit is still the one the sandbox started under (`exit`); `tests/test_sandbox_audit.py` tests
  the checks offline. Run it after every change to `sandbox.sh`, and after a restart.
- **Still reachable (owner's decisions, 2026-11-18):** the user name of an identity made before 2026-12-05 (the PC's own login,
  Wine's `C:\users\<login>`; one made since has its own, above), the time zone (`/etc/localtime`: Wine and the game read it every few seconds; the sandbox's `/etc/timezone`
  and `TZ` are the VPN exit's), the public IP. Not tested: the clipboard
  (a rootful Xwayland is expected to share it with the desktop while its window has the focus, and `own_display.sh`'s
  Xwayland has no flag to turn that off; to test: put a marker on the desktop clipboard, click into `:5`, and ask
  `:5` for its clipboard).
- `:6`'s sandbox is `~/MapleMarket-2`'s copy of `linux/sandbox.sh`: it gets all of this when `scraper-2` has this branch.

### Sandbox tells (owner, 2026-11-24: "see what we can do to fix that")

Reports in the 11-23 and 11-24 recordings that say "Wine on Linux" rather than "a Windows PC" (the full table: `client-server/docs/CATEGORIES.md`,
"Sandbox tells"). Fixed at the next sandbox start: DirectSound had no device and the game sent `Sound_DX8: DirectX 8.1 initialization failed` (C 0x194) in
every run, so `sandbox.sh` binds an ALSA config whose default is a null sink at `~/.asoundrc` inside; the registry had no `ReleaseId` (C 0x229 sent -1)
and called itself `Microsoft Windows 10`, so `sandbox_identity.put_values` sets a Windows 10 Pro 21H1's `ProductName`, `ReleaseId`, `DisplayVersion`,
`BuildLab`, `BuildLabEx` in both CurrentVersion keys; and the install date above (C 0x96 sent Wine's 2010 default and no InstallTime). Check after a restart: no C 0x194 in the first minute, `release_id` 2009 in the exit report, and C 0x96's `InstallDate|InstallTime` the account's own (not `1273299354|0`).
Not fixable here: the anti-cheat's `system_obj` `Wine `/`11.0.wine-11.0` (ntdll exports other Wine DLLs import by name), Wine's own file names, sizes
and hashes in its module list, Wine's GnuTLS fingerprint, and the counters Wine lacks (system CPU 0 %).

### Identity protocol: one identity per account (owner, 2026-11-16)

The rule for every made-up identifier the sandbox shows the game (owner: "one identity per account is the best.
please record that as the protocol"):

- **Each account gets its own identity**, made once (random) when that account is first used in the sandbox and kept
  for good: the machine-id, the MAC, the host name (Windows' `ComputerName` with it), the Windows machine ID
  (`MachineGuid`), and the user name (Linux and Wine's `C:\users\…`). The account is the `google_account` the game
  signs in with.
- **The same account always shows the same identity**, every login and every restart, so Nexon's "new device" check
  (an emailed code the scraper can't type) doesn't fire again.
- **Two accounts never share an identity**, so these identifiers can't link them. That includes the game's own marks in
  the prefix's `user.reg` (`maple_ur`, the device stamp `maple_hf2`, `maple_hf`, `maple_te`): until 2026-11-24 they
  were the prefix's, so shared (the 11-23 and 11-24 recordings: the same `maple_ur` from two accounts, and one account's
  first C 0xb9 carried a stamp issued to the other's account number).
- **Not a new identity per login**: every login would look like a new device and wait for a code.
- **Not part of an identity**: uptime (1 hour at every sandbox start, whatever the account), and Windows' `ProductId` and
  `DigitalProductId`, which stay Wine's defaults (the same on every Wine install, `wine.inf`; a made-up one would stand out).
  **The install date is part of it since 2026-11-24** (owner: "Yes, do it"): Wine's default, 2010-05-08, is the same on every Wine
  install and older than Windows 10, and the game sends it in C 0x96. Each account has its own `install_date` in identity.json (made
  once, between 2021-09-01 and 2024-11-01, kept), written as `InstallDate` (DWORD) and an agreeing `InstallTime` (QWORD, which Wine lacks) in both
  CurrentVersion keys at each start; an account that existed before gets one the first time it starts after the change.
- **What can't be per account** (the same real values for every account): the kernel version, the PCI ids, the CPU model and family, the
  public IP (the VPN exit's, per display).

**How (2026-11-16):** `linux/sandbox_identity.py`, run by `linux/sandbox.sh` at each start for the account in
`config.local.json`, keeps each account's set in `~/.config/maple-sandbox-5/id/<account>/` (`identity.json`, and the
`machine-id`, `mac`, `hostname` files the sandbox binds) and writes its `MachineGuid` and `ComputerName` into the
prefix's `system.reg` before Wine starts. The identity in use before the protocol went to physics11rz (host name
`maple`), the only account that had used the sandbox, so it didn't look like a new device (checked: logged in with no
verification). Switching accounts: change `google_account`, then `DISPLAY=:5 linux/sandbox.sh --stop`.
`tests/test_sandbox_identity.py`.

**The game's marks (2026-11-24, owner: "Yes, fix it").** At each start `sandbox_identity.switch_markers` saves the `maple_*`
values of `[Software\\Wizet\\MapleStoryClassic]` to the folder of the account that ran last (`id/<account>/markers.json`;
`~/.config/maple-sandbox-5/marker-owner` says who that is) and, when a different account starts, puts that account's saved set
in `user.reg`, or none: a new account starts like a fresh install and the game makes its own. The prefix's set at the time
of the change went to the account that was running (remathrepa); `user.reg.before-marker-split` is the registry as the
accounts shared it. The other accounts' earlier shared marks stay in Nexon's records: this stops new links, it can't remove old
ones. Check after a restart with an account switch: C 0x71's marker and the first C 0xb9's account number in the new
recording (`client-server/docs/CATEGORIES.md` A4).
**Never another account's (2026-12-02, owner: "so there is never any overlap").** A prefix that holds marks while its display's
state has no `marker-owner` yet (a copy of another display's prefix) has them set aside (`foreign-marks-<time>.json` in the state
folder) and the account starts with its own set or none. Until then the first account to start took the prefix's set over, so a
copied prefix handed the previous account's device stamp to the next one unless they were deleted by hand. A set put back leaves
out every value another account on this PC has too (the device stamp by the account number it names), and a prefix with no
marks (one rebuilt from nothing, `linux/new_display.sh --rebuild`) gets the account's own saved set back. Displays are built from
nothing now (`linux/new_display.sh`, `linux/display_walls.py`; `linux/NEW_PC_SETUP.md`, part 4).

**Not built yet: the user name.** It's still the real one: `/home/richard` is in the prefix's path, the `C:`/`Z:`
drives, Wine's `C:\users\richard` (the game's settings) and the `nxl://` hand-off's handler, and the scraper's process
checks rely on those paths, so it needs the game's home moved inside the sandbox, tested on its own.

## Running a second scraper on `:6`

Use a separate checkout (here `~/MapleMarket-2`) with its own `config.local.json` and `wine_prefix`, then:

```
cd ~/MapleMarket-2 && MM_DISPLAY=:6 linux/own_display.sh .venv/bin/python task_runner.py --mover ...
```

Its Chrome folder is `~/.config/google-chrome-maple-6`, which needs its own one-time sign-in. `linux/xdg-open` and
`linux/nexon-launcher` tell `:5`-`:9` apart by `DISPLAY` alone, because the launcher runs under `sudo`, which drops
other variables.

**`:7` (set up 2026-11-23, account `ewfcweaf@gmail.com`):** `~/MapleMarket-3` (branch `scraper-3`), `config.local.json`
copied from `:6`'s with `google_account` that account, `wine_prefix` `~/.wine-nexon-3` (a copy of `~/.wine-nexon-2` with
`AppData/Roaming/NexonLauncher`'s cookies, storage and caches removed: the launcher starts signed out), `machine`
`linux3`; Chrome `~/.config/google-chrome-maple-7` (signed in by the owner); VPN namespace `mm7` (`sudo
linux/vpn_netns.sh up 7`, then `auth 7`: the owner approves the link it prints, then `connect 7 CA <city>`). Its device
identity is `~/.config/maple-sandbox-7/id/ewfcweaf@gmail.com/`. A new account's sign-in, Google's page included, is the
owner's: a fresh Chrome first shows Chrome's terms, then the email and password page.

**`:8`, the buyer (set up 2026-11-24; owner: "a buy scraper where it does absolutely nothing except execute on buy
orders", "keep the usual sandbox logic for everything except the ip address"):** `~/MapleMarket-4` (branch `scraper-4`,
a `git worktree` of `~/MapleMarket`, `.venv` linked to its), `machine` `linux4`, its own Google account (in its
`config.local.json` only). `wine_prefix` `~/.wine-nexon-4`: a copy (the way displays were made until 2026-12-02; to be rebuilt
from nothing, `linux/NEW_PC_SETUP.md`, part 6) of `~/.wine-nexon-3` with `NexonLauncher`'s cookies,
storage and caches removed and the game's device marks (`maple_ur`, `maple_hf2`, `maple_hf`, `maple_te` in `user.reg`)
deleted, so nothing of another account comes along. `"vpn_netns": false`: no VPN namespace, this PC's own address (the
rest of the sandbox as on the other displays; `linux/sandbox.sh`'s header). The buyer's keys: `"scrape_only": false`,
`"money_account": true`, `"buy_live": true`, `"accept_test_orders": true` (test orders: a machine name ending `-test`,
under 51 mesos). It runs `task_runner.py --orders-only`, the only mode that may buy (`buyer.ORDERS_RUNNER`), and buys
only its orders' offers. A new checkout's `market.db` starts empty: the runner builds `game_items` from the display's
own game at its first trip (`shop_reader.require_game_data`; by hand: `build_game_items.py`). Keeper: `MM_DISPLAY=:8 MM_RUNNER_ARGS=--orders-only linux/keep_runner.sh 24`.

## Keeping a runner alive: `linux/keep_runner.sh`

One runner per folder (`logs/runner.lock`: a second `task_runner.py` there exits at once). The keeper starts it again
when its process is gone or its crawl log is quiet for 40 minutes, each restart in a systemd scope of its own; it does
not start it again after a stop on purpose (`stop_now.txt`, `stop_after_pass.txt`). Start the keeper in its own scope
too (an out-of-memory kill stops a whole scope):

```
systemd-run --user --scope -q --unit=mm6-keeper-$(date +%H%M%S) bash -c \
  'cd ~/MapleMarket-2 && MM_DISPLAY=:6 setsid nohup linux/keep_runner.sh 12 >/dev/null 2>&1 </dev/null & disown'
```

`12` is the hours it watches; its log is `logs/keep_runner_<N>.log`.

## The owner away from the PC: `linux/remote_view.sh`

For what only the owner may type on a display, such as Nexon's "Verify Your Account" email code after a new VPN exit,
when the owner is at another PC. The display's screen is shown in a browser, served only on this PC's Tailscale
address (the owner's own devices). One-time setup on this PC: `sudo apt install x11vnc novnc python3-websockify`,
Tailscale from tailscale.com/download, then `sudo tailscale up --accept-dns=false --hostname=<PCs tab name>` with the
owner signing in. The owner's PC needs Tailscale signed in to the same account (work-1, 2026-12-05: the home PC was
first on another Google account and saw no peer).

```
linux/remote_view.sh start 5     # prints http://<tailscale IP>:6080/vnc.html?autoconnect=1&resize=scale
linux/remote_view.sh stop        # as soon as the owner is done: an open view lets a click into a running runner
```

Stop the display's runner and keeper first, so they don't press Cancel or restart under the owner. Start them again
after the owner presses PLAY.

Pasting (owner, 2026-12-25): Ctrl+V (Cmd+V on a Mac) on the view types the owner's own clipboard into the display, where
its cursor is: English letters, digits, symbols and new lines, up to 2,000 characters (`linux/remote_view_paste.js`).
The second way: text pasted into noVNC's Clipboard panel (the left bar) is typed the same way. The link carries the
module's version (`&v=`): with the plain link the owner's Firefox showed its saved copy of the page from before the paste.
It is typed because x11vnc 0.9.16 never takes the display's clipboard from noVNC on these Xwayland displays, so noVNC's
Clipboard panel and Ctrl+V into the display's own clipboard paste nothing.

## Running monitor-filter's block loop on `:5`

The loop (`~/monitor-filter/relax/live_supervise.sh`) must also run inside the wrapper. `live_block.py` refuses to
start without `MM_NESTED`. On 2026-11-13 it was once started from a plain shell, and the game opened on the owner's
desktop.

```
cd ~/monitor-filter && rm -f relax/live/STOP && setsid nohup \
  ~/MapleMarket/linux/own_display.sh bash -c 'cd ~/monitor-filter && exec relax/live_supervise.sh --observe --soak 10 --no-msmon' \
  > relax/live/supervise.log 2>&1 < /dev/null &
```

- While it runs, the loop sets `launcher_command` to `relax/kf-launcher`, which starts the launcher under kfilter.
  It puts the old value back when it stops cleanly.
- **If the loop was killed** (not stopped with `relax/live/STOP`), check `config.local.json` and set
  `launcher_command` back to `/home/bob/.local/bin/nexon-launcher`. (A scrape on the sandboxed display no longer
  reads it, 2026-11-22: it used kfilter's launcher, which starts Wine outside the sandbox.)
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
| Sign-in went to `:5` | `tail logs/xdg-open.log` | lines start with `DISPLAY=:5` |
| A screenshot of the game | `DISPLAY=:5 MM_NESTED=1 .venv/bin/python -c "import shop_reader as sr, cv2; cv2.imwrite('shot.png', sr.grab(sr.find_game_window()))"` | `shot.png` shows the game |

## Rules and things that went wrong

- **Never start the scraper or the loop without `own_display.sh`.** Started from a plain shell, the launcher, the
  game and a Chrome open on the owner's desktop. **Enforced since 2026-11-17** (owner: "each time we launch a
  maplemarket scraper we are always doing it with the sandbox wayland"): on Linux `task_runner.py` exits at once,
  saying why, unless it runs on the game's own display (`:5`-`:9`, `MM_NESTED`) with its sandbox (`MM_SANDBOX`), and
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
  only apply on `:5`-`:9`).
- **Google's page opened on the desktop:** the WineBrowser key wasn't set from `:5`, or Chrome was started with
  the desktop's `DISPLAY`. Rerun through `own_display.sh` and check `logs/xdg-open.log`.
- **The game window is cut off at the bottom:** the display was smaller than 1440 x 900.
- **The minimap is top left:** a fresh game puts it there. With `minimap_pinned` the scraper drags it to the bottom
  right on its first channel; already-running scrapers pick this up at their next start.
- **The game's window closed but MapleStory.exe kept running** (2026-11-17: after a login-server cut it left only
  "You have been disconnected from the login server" with OK; the launcher's PLAY then only spun): the client restart
  ends such a leftover game before PLAY. If the launch still fails all its tries, it restarts everything (the sandbox
  and the display; owner: "restart everything including wayland") and tries once more, then alerts.
- **The connection drops again and again** (2026-11-17 13:28-13:59: 12 drops, the last a minute or two apart, each just
  after logging back in): more than 3 drops in a row (each within 10 min of the one before) and the runner restarts
  everything: the game and launcher closed, the sandbox (and its recorders) and the display restarted, then the
  sign-in and PLAY (`login.drop_in_a_row`; owner: "completely stop the maplemarket runner and wayland and restart
  everything").
- **Login waits at "Connecting to server":** normal after a game was ended outright. The server holds the old
  session for a short while; the scraper waits.
