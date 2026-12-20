"""linux/close_gpu_apps.sh: closes the Claude desktop app and the owner's Google Chrome while 2 game displays run, never a
display's own Chrome nor an app that holds this PC's Claude session (owner, 2026-12-20). Stand-in processes only: every
check is limited to children of this test (MM_GPU_APPS_UNDER), so nothing real is touched."""
import os, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(HERE, "linux", "close_gpu_apps.sh")
fails = 0


def check(ok, what):
    global fails
    print(("ok   " if ok else "FAIL ") + what)
    fails += 0 if ok else 1


SLEEPER = os.path.join(tempfile.mkdtemp(), "sleeper")
if subprocess.run(["sh", "-c", "command -v cc"], capture_output=True).returncode:
    print("no C compiler: skipped (it makes the stand-ins)\nOK"); sys.exit(0)
subprocess.run(["cc", "-x", "c", "-o", SLEEPER, "-"], input=b"#include <unistd.h>\nint main(void){sleep(300);return 0;}\n",
               check=True)


def fake(argv0, *args):
    """A sleeping process whose command line is exactly argv0 args... (exec -a; the sleeper ignores its arguments)."""
    cmd = "exec -a %s %s %s" % (_q(argv0), SLEEPER, " ".join(_q(a) for a in args))
    return subprocess.Popen(["bash", "-c", cmd])


def _q(s):
    return "'" + s.replace("'", "'\\''") + "'"


def alive(p):
    return p.poll() is None


def run(min_games, dry=False):
    log = tempfile.mktemp()
    env = dict(os.environ, MM_GPU_APPS_MIN=str(min_games), MM_GPU_APPS_UNDER=str(os.getpid()), MM_GPU_APPS_LOG=log)
    subprocess.run([SCRIPT] + (["--dry"] if dry else []), env=env, capture_output=True, text=True, timeout=60)
    out = open(log).read() if os.path.exists(log) else ""
    if os.path.exists(log):
        os.remove(log)
    return out


def scene():
    return {
        "xw1": fake("Xwayland", ":91", "-geometry", "1440x900"),
        "xw2": fake("Xwayland", ":92", "-geometry", "1440x900"),
        "app": fake("/usr/lib/claude-desktop/claude-desktop"),
        "helper": fake("/usr/lib/claude-desktop/claude-desktop", "--type=gpu-process"),
        "chrome": fake("/opt/google/chrome/chrome"),
        "tab": fake("/opt/google/chrome/chrome", "--type=renderer"),
        "display_chrome": fake("/opt/google/chrome/chrome", "--user-data-dir=/home/b/.config/google-chrome-maple-7"),
    }


def stop(s):
    for p in s.values():
        if alive(p):
            p.kill()
        p.wait()


# Enough games counted (real ones + the 2 stand-ins) only when the minimum is low: one past them closes nothing.
real = int(subprocess.run("pgrep -fc '^(/usr/bin/)?Xwayland :[0-9]+ .*-geometry' || true", shell=True,
                          capture_output=True, text=True).stdout.strip() or 0)

s = scene(); time.sleep(0.3)
out = run(real + 3)
check(all(alive(p) for p in s.values()) and out == "", "fewer game displays than the minimum: nothing closed, nothing logged")
stop(s)

s = scene(); time.sleep(0.3)
out = run(real + 2, dry=True)
check(all(alive(p) for p in s.values()), "--dry closes nothing")
check("would close the Claude desktop app" in out and "would close Google Chrome" in out, "--dry says what it would close")
stop(s)

s = scene(); time.sleep(0.3)
out = run(real + 2)
time.sleep(0.5)
check(not alive(s["app"]), "the Claude desktop app closed with 2 game displays")
check(not alive(s["chrome"]), "the owner's Google Chrome closed with 2 game displays")
check(alive(s["display_chrome"]), "a display's own Chrome (google-chrome-maple) kept")
check(alive(s["helper"]) and alive(s["tab"]), "helper processes (--type=) not signalled themselves")
check(out.count("closing ") == 2, "two closes logged")
stop(s)

# The app that holds this PC's Claude session is kept.
s = scene()
holder = subprocess.Popen(["bash", "-c", "exec -a /usr/lib/claude-desktop/claude-desktop bash -c "
                           + _q("(exec -a claude %s remote-control --name X) & wait" % SLEEPER)],
                          start_new_session=True)
time.sleep(0.3)
out = run(real + 2)
time.sleep(0.5)
check(alive(holder), "the app holding a `claude remote-control` kept")
check("kept the Claude desktop app" in out, "keeping it logged")
os.killpg(holder.pid, 9); holder.wait(); stop(s)

print("FAILURES: %d" % fails)
sys.exit(1 if fails else 0)
