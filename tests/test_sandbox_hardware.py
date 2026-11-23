"""linux/sandbox_hardware.py: the account's own CPU model, RAM size and graphics name (owner, 2026-11-22). Offline; the
patches are tried on Wine's real ntdll.so when it is at /opt/wine-stable, else on a made-up copy of the two code pieces.

    python tests/test_sandbox_hardware.py      ends with FAILURES: n
"""
import json
import os
import re
import struct
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "linux"))
import sandbox_hardware as sh  # noqa: E402
import sandbox_identity as si  # noqa: E402

checks = []
WINE = "/opt/wine-stable/lib/wine/x86_64-unix/ntdll.so"

# the brand code as Wine 11.0 has it (cpuid; cmp; jbe +0x6a; mov eax,0x80000002; mov ecx,esi; movb; cpuid; mov eax,[buf]; ...) and
# the physical memory code, each with filler before and after
brand = (bytes.fromhex("0fa23d0300008076") + bytes([0x6a]) + bytes.fromhex("b802000080" "89f1" "c6050000000000" "0fa2") +
         b"\x89\x05" + struct.pack("<i", 0x1000) + b"\x90" * 80 + bytes.fromhex("488b5df8c9c3"))
ram = bytes.fromhex("8b45e8" "480faf45a0" "483dff0f0000" "7730") + bytes.fromhex("31c0" "ba01000000") + b"\x90" * 40 + bytes.fromhex("48c1e80c")
fake = b"\x55" * 30 + brand + b"\xcc" * 20 + ram + b"\xcc" * 20
data = open(WINE, "rb").read() if os.path.exists(WINE) else fake

p = sh.patch_brand(data, "13th Gen Intel(R) Core(TM) i5-13400")
checks.append(("brand: same size", len(p), len(data)))
checks.append(("brand: the cpuid brand code is gone", sh.BRAND in p, False))
at = data.find(sh.BRAND)
stores = [struct.unpack_from("<I", p, at + 10 * i + 6)[0] for i in range(9)]   # (c7 05 rel32 imm32: the imm32 is at +6)
checks.append(("brand: the name's dwords are stored in order", b"".join(struct.pack("<I", x) for x in stores).rstrip(b"\0"),
               b"13th Gen Intel(R) Core(TM) i5-13400"))
checks.append(("brand: the stores go to consecutive dwords of the old buffer",
               {struct.unpack_from("<i", p, at + 10 * i + 2)[0] + at + 10 * i + 10 + 4 * (8 - i) for i in range(9)} ==
               {struct.unpack_from("<i", p, at + 2)[0] + at + 10 + 4 * 8}, True))
checks.append(("brand: the code after it as it was", p[at + 9 + data[at + 8]:], data[at + 9 + data[at + 8]:]))
try:
    sh.patch_brand(data, "x" * 44)
    checks.append(("brand: a 44-character name is refused", "accepted", "refused"))
except AssertionError:
    checks.append(("brand: a 44-character name is refused", "refused", "refused"))
try:
    sh.patch_brand(b"\x90" * 100, "x")
    checks.append(("brand: no brand code in the file is refused", "accepted", "refused"))
except AssertionError:
    checks.append(("brand: no brand code in the file is refused", "refused", "refused"))

q = sh.patch_ram(data, 16616156)
checks.append(("ram: same size, its code piece gone", (len(q), sh.TOTALRAM in q), (len(data), False)))
r = data.find(sh.TOTALRAM)
checks.append(("ram: movabs of the size in bytes, then the jump to the ja's target",
               (q[r:r + 2], struct.unpack_from("<Q", q, r + 2)[0], q[r + 10], r + 12 + q[r + 11] == r + 16 + 0x30),
               (b"\x48\xb8", 16616156 * 1024, 0xeb, True)))
checks.append(("ram: both patches together keep the brand's", sh.BRAND in sh.patch_ram(p, 16616156), False))

mem = "MemTotal:       16056620 kB\nMemFree:          362720 kB\nMemAvailable:    17000000 kB\nBuffers:          101112 kB\n"
out = sh.meminfo(mem, 16616156)
checks.append(("meminfo: MemTotal the account's, MemAvailable no more than it, the rest as it was",
               [ln.split() for ln in out.splitlines()],
               [["MemTotal:", "16616156", "kB"], ["MemFree:", "362720", "kB"], ["MemAvailable:", "16616156", "kB"], ["Buffers:", "101112", "kB"]]))
cpu = "processor\t: 0\nmodel name\t: Intel(R) Core(TM) i5-14400\ncpu MHz\t\t: 2500.0\nprocessor\t: 1\nmodel name\t: Intel(R) Core(TM) i5-14400\n"
checks.append(("cpuinfo: every model name the account's", sh.cpuinfo(cpu, "A B").count("model name\t: A B"), 2))
checks.append(("cpuinfo: nothing of this PC's model", "i5-14400" in sh.cpuinfo(cpu, "A B"), False))

with tempfile.TemporaryDirectory() as d:
    nt = os.path.join(d, "ntdll.so")
    open(nt, "wb").write(data)
    hw = {**si.new_hw(), "cpu": "A B"}   # (a name set on purpose: an experiment)
    sh.write(d, hw, nt, mem, cpu)
    checks.append(("write: all four with a CPU name set, the layer as a folder", sorted(os.listdir(d)), ["cpuinfo", "meminfo", "ntdll.so", "vklayer", "wine"]))
    checks.append(("write: the layer's library, manifest and name",
                   (sorted(os.listdir(d + "/vklayer")), open(d + "/vklayer/name").read() == hw["gpu"] + "\n"),
                   (["layer.json", "libVkLayer_mm_gpu_name.so", "name"], True)))
    os.makedirs(d + "/none")
    sh.write(d + "/none", {"cpu": "", "gpu": "", "ram_kb": 0}, nt, mem, cpu)
    checks.append(("write: an empty value leaves its file out (an experiment's one input at a time)", os.listdir(d + "/none"), []))
    only = d + "/gpu"
    os.makedirs(only)
    sh.write(only, {"cpu": "", "gpu": "G", "ram_kb": 0}, nt, mem, cpu)
    checks.append(("write: the graphics name alone", os.listdir(only), ["vklayer"]))
    sh.write(d, {"cpu": "", "gpu": "G", "ram_kb": 0}, nt, mem, cpu)
    checks.append(("write: values cleared since the last start: their files are gone, the others stay",
                   (sorted(os.listdir(d)), os.path.exists(d + "/wine/x86_64-unix/ntdll.so")), (["gpu", "none", "ntdll.so", "vklayer", "wine"], False)))

h = si.new_hw()
checks.append(("identity: no made-up CPU (the real one shows), a graphics name and a RAM size of 15.5 to 15.95 GiB",
               (h["cpu"], bool(h["gpu"]), 15.5 * 2**20 <= h["ram_kb"] <= 15.95 * 2**20, h["ram_kb"] % 4), ("", True, True, 0)))
checks.append(("identity: a new identity has it, with no CPU", si.new_identity()["hw"]["cpu"], ""))

with tempfile.TemporaryDirectory() as d:   # the real-CPU route end to end: a start after a made-up name leaves no trace of it
    nt = os.path.join(d, "ntdll.so")
    open(nt, "wb").write(data)
    sh.write(d, {"cpu": "13th Gen Intel(R) Core(TM) i5-13400", "gpu": "G", "ram_kb": 16616156}, nt, mem, cpu)
    sh.write(d, si.new_hw(), nt, mem, cpu)
    bound = open(d + "/wine/x86_64-unix/ntdll.so", "rb").read()
    checks.append(("real CPU: no cpuinfo copy, ntdll.so has Wine's brand code and the RAM patch, the layer and meminfo stay",
                   (sorted(os.listdir(d)), sh.BRAND in bound, sh.TOTALRAM in bound, b"i5-13400" in bound),
                   (["meminfo", "ntdll.so", "vklayer", "wine"], True, False, False)))

with tempfile.TemporaryDirectory() as state:
    prefix = os.path.join(state, "prefix")
    os.makedirs(prefix)
    folder = si.ensure(state, "a@b.c", prefix)
    old = json.load(open(os.path.join(folder, "identity.json")))
    first = old.pop("hw")
    json.dump(old, open(os.path.join(folder, "identity.json"), "w"))
    si.ensure(state, "a@b.c", prefix)
    again = json.load(open(os.path.join(folder, "identity.json")))["hw"]
    si.ensure(state, "a@b.c", prefix)
    checks.append(("identity: one from before gets hw once (no CPU), then keeps it",
                   (again["cpu"], json.load(open(os.path.join(folder, "identity.json")))["hw"] == again), ("", True)))
    # one with the made-up CPU of 2026-11-22: cleared once, graphics name and RAM kept, and then stable
    made_up = {**again, "cpu": "13th Gen Intel(R) Core(TM) i5-13400"}
    json.dump({**old, "hw": made_up}, open(os.path.join(folder, "identity.json"), "w"))
    si.ensure(state, "a@b.c", prefix)
    after = json.load(open(os.path.join(folder, "identity.json")))["hw"]
    si.ensure(state, "a@b.c", prefix)
    checks.append(("identity: the made-up CPU is cleared once, gpu and RAM kept, then stable",
                   (after, json.load(open(os.path.join(folder, "identity.json")))["hw"]), ({**made_up, "cpu": ""}, after)))
    json.dump({**old, "hw": {**made_up, "cpu": "Test CPU"}}, open(os.path.join(folder, "identity.json"), "w"))
    si.ensure(state, "a@b.c", prefix)
    checks.append(("identity: another name set on purpose (an experiment) is left alone",
                   json.load(open(os.path.join(folder, "identity.json")))["hw"]["cpu"], "Test CPU"))

bad = 0
for name, got, want in checks:
    good = got == want
    bad += not good
    print(("ok  " if good else "FAIL"), name, "" if good else f"(got {got!r}, want {want!r})")
print("FAILURES:", bad)
sys.exit(1 if bad else 0)
