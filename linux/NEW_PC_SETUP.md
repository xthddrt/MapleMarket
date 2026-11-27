# New Linux PC: from nothing to a running scraper or buyer

The short path. The details and the reasons are in `linux/RUN_ON_OWN_DISPLAY.md` and `LINUX_PORT.md`.
Steps marked **owner** need the owner's hands: passwords, approvals, the token.

## 1. The PC (once)

- Ubuntu with GNOME on **Wayland**. Under Settings, set Screen Blank to Never, Automatic Suspend to Off and Screen Lock to off.
- Passwordless sudo for this user. The sandbox and VPN scripts run `sudo -n`.
- Packages:
  ```
  sudo apt install git xwayland x11-utils bubblewrap passt winetricks python3.12-venv python3.12-dev build-essential
  ```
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

Steps 2 and 3 change the prefix. Run them with the launcher and the game closed and the display's sandbox stopped
(`DISPLAY=:5 linux/sandbox.sh --stop`): a second wineserver on the prefix breaks it, and the sandbox's own wineserver
writes over the changes when it exits.

1. Install the Nexon launcher and MapleStory into a prefix of their own, `~/.wine-nexon`.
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
| `token` | **owner** | **owner** |
| `wine_prefix` / `launcher_command` | `~/.wine-nexon` / `~/.local/bin/nexon-launcher` | the same |
| `google_account` | this display's account | its own account |
| `minimap_pinned` | `true` | `true` |
| `scrape_only` | `true` | `false` |
| `money_account`, `buy_live` | — | `true` |
| `vpn_netns` | (leave unset: VPN on) | `false` |

Then load the database from the server:

```
.venv/bin/python sync_client.py --bootstrap
```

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

It fixes what it can and lists every TODO. Run it until none are left.

Every runner starts through a keeper, in a systemd scope of its own. An out-of-memory kill takes down the whole scope.

**Scraper:**

```
systemd-run --user --scope -q --unit=mm5-keeper-$(date +%H%M%S) bash -c 'cd ~/MapleMarket && MM_DISPLAY=:5 setsid nohup linux/keep_runner.sh 24 >/dev/null 2>&1 </dev/null & disown'
```

**Buyer:** the same command with `MM_RUNNER_ARGS=--orders-only` added before `linux/keep_runner.sh`. The buyer also needs item data before its first run. Copy the `game_items` and `item_kinds` tables from a scraper's `market.db`, or run:

```
.venv/bin/python build_game_items.py
```

Watch progress in `logs/crawl_*.log` and `logs/keep_runner_<N>.log`. To stop: `touch stop_after_pass.txt`, or right away with:

```
.venv/bin/python tools/stop_runner.py
```

## More displays on the same PC (`:6` to `:9`)

Each display needs its own:

- **Checkout:**
  ```
  git -C ~/MapleMarket worktree add ~/MapleMarket-N <branch>
  ```
  Link `.venv` from `~/MapleMarket`.
- **Wine prefix:** copy an existing one to `~/.wine-nexon-N`. In the copy, delete `NexonLauncher`'s cookies, storage and caches, and the `maple_*` device marks in `user.reg`.
- **Chrome folder:** `~/.config/google-chrome-maple-<display>`, signed in once by the owner.
- **Google account, `machine` name and VPN namespace.**

Start it with `MM_DISPLAY=:<display>` in front of the setup and keeper commands. Each display uses about 4 GB of RAM.
