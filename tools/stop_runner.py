"""Stop this PC's runner NOW (owner, 2026-10-15: "i need the runner script to stop asap when i request stop in the chat.
there was way too long of a delay earlier"): the scheduled task ended at once (not stop_now.txt, which waits for the
room or the buy-order trip in hand to finish: ~20 min on 10-15 17:40), then every movement key let go in the game (a
runner ended mid-walk otherwise leaves an arrow held: AMWF 08:46), and the task's state shown. Windows, and Linux
(no scheduled task there: the Python processes running task_runner.py ended, as `schtasks /End` does); the Mac stops
its own runner its own way.

    .venv\\Scripts\\python.exe tools\\stop_runner.py       (Linux: .venv/bin/python tools/stop_runner.py)
"""
import os
import signal
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
TASK = "MapleMarketCrawler"


LINUX = sys.platform.startswith("linux")


def _runner_pids():
    """Python running task_runner.py (its flags allowed), not a shell, editor or pager whose arguments name it; on Linux
    only this checkout's: a second scraper on another display runs its own checkout (MapleMarket-2 on :6), and stopping
    :5's runner must leave it alone (2026-11-17: both on one PC)."""
    out = subprocess.run(["pgrep", "-f", r"^[^ ]*python[^ ]*( -[^ ]+)* ([^ ]*/)?task_runner\.py( |$)"],
                         capture_output=True, text=True).stdout
    return [int(p) for p in out.split() if not LINUX or _checkout_of(int(p)) == os.path.realpath(ROOT)]


def _checkout_of(pid):
    """The folder of the task_runner.py a process runs (its path taken from the process's own working folder)."""
    try:
        args = open(f"/proc/{pid}/cmdline", "rb").read().decode(errors="replace").split("\0")
        script = next(a for a in args if os.path.basename(a) == "task_runner.py")
        return os.path.dirname(os.path.realpath(os.path.join(os.readlink(f"/proc/{pid}/cwd"), script)))
    except (OSError, StopIteration):
        return None


def task_status():
    if LINUX:
        return "Running" if _runner_pids() else "Ended"
    out = subprocess.run(["schtasks", "/Query", "/TN", TASK, "/FO", "LIST"], capture_output=True, text=True).stdout
    return next((l.split(":", 1)[1].strip() for l in out.splitlines() if l.lower().startswith("status")), "?")


def _display_of(pid):
    """The game display a runner works on (its MM_DISPLAY), or None."""
    try:
        env = open(f"/proc/{pid}/environ", "rb").read().split(b"\0")
    except OSError:
        return None
    return next((e[11:].decode() for e in env if e.startswith(b"MM_DISPLAY=")), None)


def main():
    t0 = time.time()
    if LINUX:
        # (the keys are let go on the runner's own display, whatever this shell's DISPLAY: run without it, "no game
        #  window" was found and a runner stopped mid-walk kept its arrow held, 2026-12-03; the runner lets go itself
        #  too, at SIGTERM)
        disp = next(filter(None, map(_display_of, _runner_pids())), None) or os.environ.get("MM_DISPLAY")
        if disp:
            os.environ["DISPLAY"] = os.environ["MM_DISPLAY"] = disp
        for pid in _runner_pids():
            try:
                os.kill(pid, signal.SIGTERM)
            except OSError:
                pass
    else:
        subprocess.run(["schtasks", "/End", "/TN", TASK], capture_output=True, text=True)
    for _ in range(20):   # (the task ends within a second or two)
        if task_status() != "Running":
            break
        time.sleep(0.25)
    released = "no game window"
    try:
        import game_io as gio
        h = gio.find_window("MapleStory")
        if h:
            if not gio.activate(h) and not gio.is_foreground(h):   # (as shop_reader.bring_to_front: its title bar)
                gio.set_cursor_pos(*gio.title_bar_point(h))
                time.sleep(0.1)
                gio.mouse_down()
                time.sleep(0.05)
                gio.mouse_up()
            time.sleep(0.3)
            if gio.game_is_in_front(h, h, "MapleStory")[0]:   # (only into the game: never another window)
                for k in gio.MOVE_KEYS:
                    gio.key_up(k)
                if LINUX:
                    # A runner stopped mid-click leaves its button down on the game's display (XTest's: our release
                    # lets it go), and every click after is ignored (2026-11-15 18:18: the next run waited on it)
                    from game_io import linux as gl
                    if gl._stuck_button() == 1:
                        gio.mouse_up()
                released = "keys released"
            else:
                released = "keys not released (the game wouldn't come to the front)"
    except Exception as e:   # noqa: BLE001  (no game open: nothing to let go)
        released = f"keys not released ({type(e).__name__}: {e})"
    for f in ("stop_now.txt", "stop_after_pass.txt"):   # (a stop asked for earlier isn't left for the next start)
        try:
            os.remove(os.path.join(ROOT, f))
        except OSError:
            pass
    print(f"runner stopped in {time.time() - t0:.1f} s: task {task_status()}; {released}")


if __name__ == "__main__":
    main()
