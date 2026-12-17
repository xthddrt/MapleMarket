# A Mini PC's memory: the agreed setup

Owner, 2026-12-12: "ok so im working on minimizing memory usage in a mini-pc to allow for 2 wayland scrapers at the same
time", then "i want to directly give another claude session on another mini pc the document and they can implement
exactly". Agreed on mini-1 and linux-B (mini-2): four cuts. A Claude session on a Mini follows this file top to bottom.
The steps marked **owner** need the owner at the PC, for a password or a sign-in. None of it touches a display, its
checkout (`~/MapleMarket-N`), the game or its files; the scrapers keep running through every step.

**The Minis share one monitor and keyboard through a switch** (owner, 2026-12-12), so a Mini the switch isn't on has no
screen: no ssh, no remote desktop, only its Claude session. For the owner's steps (2, 3.2, 3.3, 3.6) the owner switches
the monitor and keyboard to this Mini, then away again: a Mini with a screen attached is being tested as the cause of
GPU hangs (linux-B has them all day, mini-1 without a screen never; 2026-12-12), so don't leave it on one Mini.

| | cut | who | saves (measured 2026-12-12) |
|---|---|---|---|
| 1 | the desktop's extras off (`linux/memtrim.sh`) | agent, no sudo | 0.1-0.3 GB |
| 2 | compressed swap in RAM, zram (`linux/zram.sh`) | **owner** (sudo) | a memory surge swaps into RAM, not the disk: 1.7 GB held in 0.8 GB (linux-B) |
| 3 | the Claude desktop app replaced by Claude Code under Remote Control | **owner** (sign-in, quit) and agent | ~1.3 GB RAM + 0.6 GB swap, against ~0.3 GB |
| 4 | the desktop's own Chrome closed | agent, no sudo | ~0.9 GB with its swap |

What each step measured: `linux/MULTI_DISPLAY_PERFORMANCE.md` ("mini-1", "linux-B").

## 0. Before

The scripts are on main; update the PC's own checkout (never a display's):
```bash
git -C ~/MapleMarket pull --ff-only
```
The "before", to report the gain:
```bash
free -m; swapon --show; cat /proc/pressure/memory
```

## 1. The desktop's extras off (agent)

```bash
~/MapleMarket/linux/memtrim.sh --apply
```
The calendar and address services, the file indexer, update pop-ups, desktop icons and the phone/camera watchers: off
now and at every login. Check: `~/MapleMarket/linux/memtrim.sh --check` prints nothing (exit 0). Undo:
`linux/memtrim.sh --undo`. (`linux/NEW_PC_SETUP.md` part 1, step 7: the default on every game PC.)

## 2. Compressed swap, zram (owner)

The **owner**, in a terminal of the desktop's own (Ctrl+Alt+T), one password:
```bash
sudo ~/MapleMarket/linux/zram.sh --apply
```
Not from the Claude app's Terminal panel, its `!` box or its Run buttons: sudo is refused there after the app has
restarted itself ("no new privileges"), and not from the Remote Control session either (it has no terminal to type a
password in). On a PC whose sudo needs no password for any command (linux-B), the agent runs it with `sudo -n`.

It installs zram-tools and sets: zstd, 50% of RAM, priority 100 (used before the disk swap file, which stays as
overflow), `vm.swappiness=100` and `vm.page-cluster=0`; now and at every boot, no reboot. Why each value: the top of
`linux/zram.sh`. Check: `~/MapleMarket/linux/zram.sh --check` prints nothing (exit 0); `linux/zram.sh` shows how much it
holds. Undo: `sudo linux/zram.sh --undo`. `linux/setup_own_display.sh` shows a TODO on a PC under 12 GB without it.

## 3. Claude without the desktop app (owner and agent)

What changes: the app's session ends when the owner quits the app (step 3.6). The service starts a **new** session in
`~/MapleMarket`: it knows the project's CLAUDE.md and the memory directory
(`~/.claude/projects/-home-<user>-MapleMarket/memory/`), not the app session's conversation. Other sessions message it
as before (ListAgents), and the owner finds it in the phone app under Code. Lost without the app: its windows, the
browser pane, the Terminal panel, inline charts and side-session tools.

1. **Claude Code on the PC** (agent), from the app's own copy:
   ```bash
   install -m 755 "$(ls -d ~/.config/Claude/claude-code/*/*/claude | sort -V | tail -1)" ~/.local/bin/claude
   ```
2. **Sign it in once** (**owner**; a browser opens on the desktop). From the app's Terminal panel the browser needs the
   desktop's display named, or it opens nowhere:
   ```bash
   DISPLAY=:0 WAYLAND_DISPLAY=wayland-0 BROWSER=/usr/bin/google-chrome ~/.local/bin/claude auth login --claudeai
   ```
   This opens the desktop's Chrome if it was closed; step 4 closes it again.
3. **Remote Control's two questions, once** (**owner**, at a terminal): `y`, then `1` (same-dir), then Ctrl+C:
   ```bash
   cd ~/MapleMarket && ~/.local/bin/claude remote-control
   ```
4. **The service** (agent). Its name is this PC's name plus `-NA` (no app: `Mini-2-NA`), so it never shares a name with
   the app's session while both run (on mini-1 they did for 9 minutes, both answering to "Mini-1"):
   ```bash
   N=Mini-2-NA; cp ~/MapleMarket/linux/claude-remote-control.service ~/.config/systemd/user/ && mkdir -p ~/.config/systemd/user/claude-remote-control.service.d && printf '[Service]\nEnvironment=MM_CLAUDE_NAME=%s\n' "$N" > ~/.config/systemd/user/claude-remote-control.service.d/name.conf && systemctl --user daemon-reload && systemctl --user enable --now claude-remote-control.service
   ```
5. **Check it before the app goes** (agent, from the app's session): ListAgents shows the new name, and a message to it
   gets a reply. Then save what the next session needs in a memory note: the memory directory carries over, the
   conversation doesn't.
6. **Quit the app** (**owner**): File > Quit, or Ctrl+Q (closing its window leaves it running). Check:
   `pgrep -x claude-desktop` prints nothing. Nothing reopens it at login. It stays installed and apt keeps it updated;
   `sudo apt-mark hold claude-desktop`, or removing it, is the owner's choice.

From then on:
- **After a reboot** nothing runs, neither the game displays nor this service, until the owner switches the monitor to
  this Mini and logs in at the desktop, unless it is set up to come back by itself: `linux/AFTER_REBOOT.md` (automatic
  login, the displays, this service; the owner's choice for each PC). `sudo loginctl enable-linger $USER` alone brings back
  this service only, not the displays.
- **Other PCs' sessions** address it by its new name (`Mini-2-NA`) from 3.4 on.
- **Updates:** `~/.local/bin/claude update` (the copy doesn't follow the app's updates).
- **A new name:** edit `name.conf`, then `systemctl --user daemon-reload && systemctl --user restart
  claude-remote-control`. The restart ends the running session and a new one starts under the new name; a name changed
  without the restart only takes effect at the next one (or reboot). Keeping `-NA` or going back to the plain name
  (`Mini-2`) once the app is gone is the owner's choice; if renamed, do it right after 3.6, before the new session has
  work. Other PCs' sessions find it by ListAgents under whichever name it has.
- **A unit with no `/usr/sbin` in its PATH** (installed before it was added; `grep PATH
  ~/.config/systemd/user/claude-remote-control.service`): `sysctl`, `swapon`, `zramctl` and `ip` are "not found" in its
  session. Copy the unit again (the `cp` of 3.4) and restart it as above.
- `journalctl --user -u claude-remote-control` fills with Remote Control's screen (status lines, "space to show QR
  code"): harmless.

**Or with the app's conversation as its past** (linux-home-2, owner 2026-12-17: "set up a remote-control no app version of
this session on this pc ... close the app on this computer so that it is still fully communicatable from another one"):
instead of 3.3 to 3.6, `linux/claude-session.service` (install lines at its top, the session's name in the app as
MM_CLAUDE_NAME). Claude Code runs under Remote Control as that name plus -NA (HOME-2-NA), the app open or closed. Its first
start copies the app's conversation; from then on it's a conversation of its own, gone on with after every restart, and what
is said in one isn't in the other. (On its first morning it was the app's own conversation, handed over as the app opened:
that stopped it in the middle of a reply, and a stopped session is archived.) Its first start answers nothing by itself: run
it once in a terminal, or answer its screens through `$XDG_RUNTIME_DIR/claude-session/keys` (the theme, the security notes;
`--no-chrome` skips the browser question).

## 4. The desktop's own Chrome closed (agent)

```bash
~/MapleMarket/linux/memtrim.sh --apply --close-chrome
```
(`--close-chrome` alone only shows the status.) Only the desktop's own Chrome: a display's sandboxed Chrome, for its
sign-in, is never touched. Nothing reopens it at login. Opened by hand for a sign-in later, the same command closes it.
Check: `~/MapleMarket/linux/memtrim.sh | grep 'desktop Chrome'` says `closed`.

## 5. Check all four, and report

```bash
cd ~/MapleMarket
linux/memtrim.sh --check && echo "1 extras: off"
linux/zram.sh --check && echo "2 zram: set"
systemctl --user is-active -q claude-remote-control && ! pgrep -x claude-desktop >/dev/null && echo "3 Claude: the service, no app"
linux/memtrim.sh | grep 'desktop Chrome'
free -m; swapon --show; /usr/sbin/zramctl; cat /proc/pressure/memory
```
Four lines (the last `desktop Chrome ... closed`), then the "after". Each running display still reads rooms: new
`Room N:` lines in its newest `~/MapleMarket-N/logs/crawl_*.log`. Report the before and after to the owner.

## Where it is done

As of 2026-12-12: mini-1 steps 1, 3, 4 (step 2 waits for the owner's sudo; its installed unit has the PATH without
`/usr/sbin`, and its name `Mini-1-NA` is set but not live: both take effect at the owner's next restart of the service,
which ends the running session); linux-B steps 1, 2 (3 and 4 not yet).
