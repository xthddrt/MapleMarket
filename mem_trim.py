"""Hand memory the process freed back to the system (owner, 2026-12-11: "what is using all that memory [in the runner].
and what is actually needed vs we can cut or tighten" / "Yes, build them").

glibc keeps what Python, OpenCV and onnxruntime free inside its heaps for reuse: an OCR read's large buffers, a feed's
parsed copy, the frames. A runner held ~60-130 MB of it after a few reads (measured offline, 2026-12-11: 274 -> 159 MB
with this and shop_reader.same_models and buyer.TextItems). malloc_trim(0) returns it. Linux (glibc) only: elsewhere
nothing is done.

    trim()            at most once every MIN_GAP_S (a few ms each); force=True: now
    start(every_s)    a daemon thread trimming every every_s (task_runner.py, sync_client.py)
"""
import ctypes
import sys
import threading
import time

MIN_GAP_S = 30.0
EVERY_S = 60.0
_libc = [None]
_last = [0.0]
_lock = threading.Lock()


def trim(force=False):
    """Return freed heap memory to the system; True when it ran."""
    if not sys.platform.startswith("linux"):
        return False
    with _lock:
        now = time.monotonic()
        if not force and now - _last[0] < MIN_GAP_S:
            return False
        _last[0] = now
    try:
        if _libc[0] is None:
            _libc[0] = ctypes.CDLL("libc.so.6")
        _libc[0].malloc_trim(0)   # (ctypes lets the other threads run meanwhile; glibc locks each heap as it goes)
        return True
    except (OSError, AttributeError):   # (not glibc: musl has no malloc_trim)
        return False


_thread = [None]


def start(every_s=EVERY_S):
    """A daemon thread that trims every every_s seconds for the life of the process (Linux only); one a process: a
    second call returns the first's. It waits on its own Event, not time.sleep (a test that fakes time.sleep, as
    tests/test_sync_final.py does, would otherwise make it spin or send its signals)."""
    if not sys.platform.startswith("linux"):
        return None
    with _lock:
        if _thread[0] is not None and _thread[0].is_alive():
            return _thread[0]
        wake = threading.Event()

        def loop():
            while not wake.wait(every_s):
                trim(force=True)

        t = _thread[0] = threading.Thread(target=loop, name="mem trim", daemon=True)
    t.start()
    return t
