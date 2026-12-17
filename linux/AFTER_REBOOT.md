# A PC that comes back by itself after a reboot or a power cut

Owner, 2026-12-17: "lets set it up auto restart everything after a reboot"; "push the proper framework to github so other
home and mini and work pc can reused it". Until then nothing started until somebody logged in at the desktop and started each
part by hand. Set up and proven on linux-home-2 on 2026-12-17 (a real reboot: the desktop 4 s after the start, this shift's
four displays 2 minutes later, nobody at the PC).

What comes back, in this order: the PC (after a power cut), the desktop, this shift's displays with their runners and
keepers, the buyers' report timers, Claude without the app. What doesn't: a game patch still needs a Claude session
(PATCH_UPDATE.md); `patch_check.py` tells it (linux-home-2).

Each step can be done alone and run again. **Owner** steps need the PC's password or its screen; the others are the PC's
Claude's, on the owner's word.

1. **The code:** `git pull` in `~/MapleMarket`.
2. **On after a power cut** (**owner**, in the BIOS): the setting is called After Power Loss, AC Power Recovery or Restore on
   AC Power Loss; set it to On (Power On), save with F10. On some PCs Linux can open the BIOS at the next start:
   `systemctl reboot --firmware-setup`.
3. **Automatic login** (**owner**; their choice, for each PC). The displays are windows of the desktop, so nothing can start
   before a login. Whoever is at the PC then has the desktop without a password.
   ```bash
   sudo cp -n /etc/gdm3/custom.conf /etc/gdm3/custom.conf.before-autologin && sudo sed -i -E "s/^#? *AutomaticLoginEnable *=.*/AutomaticLoginEnable=true/; s/^#? *AutomaticLogin *=.*/AutomaticLogin=$USER/" /etc/gdm3/custom.conf && grep ^Automatic /etc/gdm3/custom.conf
   ```
   Two lines must come out. The passwords kept by the desktop (its keyring) stay locked after such a login: the first
   `git push` may ask for the password on the PC's screen. The displays don't need it.
4. **The displays:** the shift timer installed again, with the groups it has now (`systemctl --user cat mm-shift-follow.service
   | grep ExecStart`): it then looks 90 s and 5 min after a login too, and starts again what this shift had started before it.
   ```bash
   linux/shift_follow.sh GROUP [GROUP ...] --install
   ```
   A drop-in of the timer with an empty `OnCalendar=` clears those two looks: say `OnStartupSec=90` and `OnStartupSec=5min`
   again in it. A PC without shifts keeps its displays by hand (`linux/NEW_PC_SETUP.md`, 4.7).
5. **The buyers' report timers**, on a PC with buyer/seller displays: `linux/buyer_report_timers.sh N [N ...]`.
6. **Claude without the app.** It starts once the network answers (`linux/net_wait.sh`): started before the Wi-Fi it ran on
   with nobody able to reach it.
   - Its service is there already: the new unit in its place. It counts from the next start; the session that runs now goes on.
     ```bash
     cp ~/MapleMarket/linux/claude-remote-control.service ~/.config/systemd/user/ && systemctl --user daemon-reload
     ```
   - None yet: `linux/MINI_PC_MEMORY.md`, step 3. Two ways: `claude-remote-control.service`, a new conversation at each start
     (HOME-1, the Minis); `claude-session.service`, one conversation gone on with after every start, its past the app's
     (linux-home-2), which is also started again when it is cut off while idle.
7. **The check**, 6 minutes after a login, reads only:
   ```bash
   linux/after_reboot.sh
   ```
   `NOT` at the start of a line names what isn't right, and what puts it right. The proof is a reboot, at a moment the owner
   picks: it ends every display and session of the PC.

Not known yet: whether a Mini with no monitor on it (they share one) brings its desktop up. Try one Mini first.
