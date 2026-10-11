# Opt this process out of Windows power throttling (same as task_runner.py): OCR is ~8x slower without it.
# (Windows only: on macOS nothing to do for a script run from Terminal.)
import sys
if sys.platform == "win32":
    import ctypes, ctypes.wintypes as wt
    class PT(ctypes.Structure):
        _fields_ = [("Version", wt.DWORD), ("ControlMask", wt.DWORD), ("StateMask", wt.DWORD)]
    k32 = ctypes.windll.kernel32
    k32.GetCurrentProcess.restype = wt.HANDLE
    k32.SetProcessInformation.argtypes = [wt.HANDLE, ctypes.c_int, ctypes.c_void_p, wt.DWORD]
    x = PT(1, 1, 0)
    assert k32.SetProcessInformation(k32.GetCurrentProcess(), 4, ctypes.byref(x), ctypes.sizeof(x))
