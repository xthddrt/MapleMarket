"""Fast screenshots of an X window: MIT-SHM through libxcb (ctypes), the picture written by the X server straight
into memory shared with us. game_io/linux.py's capture() uses it and falls back to python-xlib's GetImage when it
gives None.

Why (linux-B, i5-6500T, 2026-11-27): python-xlib reads a 1366 x 768 GetImage reply in Python, 43 ms each, and the
mover takes one a step while it rushes through a portal, waits for the new map and leaves a room: 45% of the runner's
main thread in a 4-minute profile (py-spy), and each room's way in and out ~0.5 s slower than on the faster PCs. Here:
a few ms.

XCB, not Xlib: Xlib ends the process when its connection breaks (the display restarted: the keeper does that after a
GPU hang, own_display.sh when the window was closed); XCB reports it, and this connects again on the next call.
Any failure (no libxcb-shm, no MIT-SHM, another IPC namespace, a window of another depth, an X error) gives None.
"""
import ctypes
import ctypes.util
import os
import threading

import numpy as np

try:
    import cv2
except ImportError:   # (the copy below without it: numpy, a little slower)
    cv2 = None

_lock = threading.Lock()
_state = {"conn": None, "display": None, "seg": None, "shmid": None, "addr": None, "size": 0, "off": False}
_libs = {}

IPC_PRIVATE, IPC_CREAT, IPC_RMID = 0, 0o1000, 0
Z_PIXMAP = 2


class _Cookie(ctypes.Structure):
    _fields_ = [("sequence", ctypes.c_uint)]


class _ShmGetImageReply(ctypes.Structure):
    _fields_ = [("response_type", ctypes.c_uint8), ("depth", ctypes.c_uint8), ("sequence", ctypes.c_uint16),
                ("length", ctypes.c_uint32), ("visual", ctypes.c_uint32), ("size", ctypes.c_uint32)]


def _load():
    if _libs:
        return _libs
    xcb = ctypes.CDLL(ctypes.util.find_library("xcb") or "libxcb.so.1")
    shm = ctypes.CDLL(ctypes.util.find_library("xcb-shm") or "libxcb-shm.so.0")
    libc = ctypes.CDLL(None, use_errno=True)
    xcb.xcb_connect.restype = ctypes.c_void_p
    xcb.xcb_connect.argtypes = [ctypes.c_char_p, ctypes.POINTER(ctypes.c_int)]
    xcb.xcb_connection_has_error.argtypes = [ctypes.c_void_p]
    xcb.xcb_disconnect.argtypes = [ctypes.c_void_p]
    xcb.xcb_generate_id.restype = ctypes.c_uint32
    xcb.xcb_generate_id.argtypes = [ctypes.c_void_p]
    xcb.xcb_request_check.restype = ctypes.c_void_p
    xcb.xcb_request_check.argtypes = [ctypes.c_void_p, _Cookie]
    shm.xcb_shm_attach_checked.restype = _Cookie
    shm.xcb_shm_attach_checked.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint8]
    shm.xcb_shm_detach.restype = _Cookie
    shm.xcb_shm_detach.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    shm.xcb_shm_get_image.restype = _Cookie
    shm.xcb_shm_get_image.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int16, ctypes.c_int16,
                                      ctypes.c_uint16, ctypes.c_uint16, ctypes.c_uint32, ctypes.c_uint8,
                                      ctypes.c_uint32, ctypes.c_uint32]
    shm.xcb_shm_get_image_reply.restype = ctypes.POINTER(_ShmGetImageReply)
    shm.xcb_shm_get_image_reply.argtypes = [ctypes.c_void_p, _Cookie, ctypes.POINTER(ctypes.c_void_p)]
    libc.shmget.restype = ctypes.c_int
    libc.shmget.argtypes = [ctypes.c_int, ctypes.c_size_t, ctypes.c_int]
    libc.shmat.restype = ctypes.c_void_p
    libc.shmat.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.c_int]
    libc.shmdt.argtypes = [ctypes.c_void_p]
    libc.shmctl.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_void_p]
    libc.free.argtypes = [ctypes.c_void_p]
    _libs.update(xcb=xcb, shm=shm, libc=libc)
    return _libs


def _close():
    """The connection and the shared memory let go (the server detaches the segment when the connection ends)."""
    libs, s = _libs, _state
    if s["addr"]:
        libs["libc"].shmdt(s["addr"])
    if s["conn"]:
        libs["xcb"].xcb_disconnect(s["conn"])
    s.update(conn=None, display=None, seg=None, shmid=None, addr=None, size=0)


def _ready(size):
    """A live connection to this DISPLAY with a shared segment of at least size bytes attached, or False."""
    libs, s = _load(), _state
    disp = os.environ.get("DISPLAY", "")
    if s["conn"] and (s["display"] != disp or libs["xcb"].xcb_connection_has_error(s["conn"])):
        _close()   # (the display restarted, or another one now)
    if s["conn"] and s["size"] >= size:
        return True
    if not s["conn"]:
        conn = libs["xcb"].xcb_connect(disp.encode(), None)
        if not conn or libs["xcb"].xcb_connection_has_error(conn):
            if conn:
                libs["xcb"].xcb_disconnect(conn)
            return False
        s.update(conn=conn, display=disp)
    elif s["seg"] is not None:   # (a bigger picture than the segment: a new one)
        libs["shm"].xcb_shm_detach(s["conn"], s["seg"])
        libs["libc"].shmdt(s["addr"])
        s.update(seg=None, addr=None, size=0)
    shmid = libs["libc"].shmget(IPC_PRIVATE, size, IPC_CREAT | 0o600)
    if shmid < 0:
        _close()
        return False
    addr = libs["libc"].shmat(shmid, None, 0)
    if addr in (None, ctypes.c_void_p(-1).value):
        libs["libc"].shmctl(shmid, IPC_RMID, None)
        _close()
        return False
    seg = libs["xcb"].xcb_generate_id(s["conn"])
    err = libs["xcb"].xcb_request_check(s["conn"], libs["shm"].xcb_shm_attach_checked(s["conn"], seg, shmid, 0))
    libs["libc"].shmctl(shmid, IPC_RMID, None)   # (gone once both sides let go: never left behind)
    if err:   # (no MIT-SHM, or the server can't see our segment: another IPC namespace)
        libs["libc"].free(err)
        libs["libc"].shmdt(addr)
        _close()
        return False
    s.update(seg=seg, shmid=shmid, addr=addr, size=size)
    return True


def capture(wid, x, y, w, h):
    """The window's area (x, y, w, h), in its own coordinates, as an h x w x 3 BGR array; None if this way can't."""
    if _state["off"] or w <= 0 or h <= 0:
        return None
    with _lock:
        try:
            if not _ready(w * h * 4):
                return None
            libs, s = _libs, _state
            err = ctypes.c_void_p()
            cookie = libs["shm"].xcb_shm_get_image(s["conn"], wid, x, y, w, h, 0xFFFFFFFF, Z_PIXMAP, s["seg"], 0)
            reply = libs["shm"].xcb_shm_get_image_reply(s["conn"], cookie, ctypes.byref(err))
            if err.value:   # (BadMatch: the area not all inside the window and on screen, or it's minimised)
                libs["libc"].free(err)
            if not reply:
                return None
            try:
                depth, size = reply.contents.depth, reply.contents.size
            finally:
                libs["libc"].free(reply)
            if depth not in (24, 32) or size != w * h * 4:
                return None
            bgrx = np.ctypeslib.as_array((ctypes.c_uint8 * size).from_address(s["addr"])).reshape(h, w, 4)
            return cv2.cvtColor(bgrx, cv2.COLOR_BGRA2BGR) if cv2 is not None else bgrx[..., :3].copy()
        except OSError:   # (no libxcb or libxcb-shm on this PC: python-xlib from now on)
            _state["off"] = True
            return None
