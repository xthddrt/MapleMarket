"""The account's own graphics card name and RAM size, and (only when set) CPU model, inside the sandbox (owner, 2026-11-22: "can we not
also sandbox cpu model, graphics name and 15GB of RAM?"; linux/sandbox.sh binds the results inside only). The CPU model is no longer
made up: "Use real CPU name" (owner, 2026-11-22), because the anti-cheat runs cpuid itself and hashes the real brand string into its
hardware id; identity.json's hw.cpu stays empty, which leaves Wine's cpuid code and /proc/cpuinfo alone (the code below still patches
a name when one is set, for an experiment).

usage: sandbox_hardware.py <the account's identity folder> <Wine's unix ntdll.so> <the host's /proc/meminfo> <its /proc/cpuinfo>

Wine takes the CPU model from the cpuid instruction (ntdll.so's start-up code keeps it in a 48-byte buffer: the registry's
ProcessorNameString, WMI's Win32_Processor.Name, the game's CPU line), the RAM from the sysinfo() call (GlobalMemoryStatusEx, WMI's
TotalPhysicalMemory; not /proc/meminfo) and the graphics card from the Vulkan driver's device name (Wine's display devices, WMI's
Win32_VideoController, DXVK's DXGI adapter). Each gets one made-up value per account, the same in every channel (the CPU model only when set):
  - ntdll.so: the cpuid calls for the brand string become stores of the account's name, and the physical memory size the account's
    (same size, the code after them untouched);
  - meminfo, cpuinfo: this PC's /proc files with MemTotal and the "model name" lines the account's (for a program that reads them
    through Wine's Z: drive; the other lines are the moment's own);
  - vklayer/: a Vulkan layer (linux/vk_name_layer.c, compiled here with gcc) that writes the name over every deviceName; DXVK's own
    override (dxgi.customDeviceDesc) was tried first and doesn't reach Wine's display devices, so not the anti-cheat's gpu line.
The identity folder's identity.json "hw" ({cpu, gpu, ram_kb}) holds the values; an empty value leaves that one alone (cpu: always, now).
"""
import json
import os
import re
import shutil
import struct
import subprocess
import sys

# cpuid(0x80000000); if the highest leaf is below 0x80000004 skip the brand, else cpuid 0x80000002..4 into a buffer
# (ntdll.so's init_cpu_info): "cpuid; cmp eax,0x80000003; jbe rel8", the jbe going to the function's end.
BRAND = bytes.fromhex("0fa2" "3d03000080" "76")


def patch_brand(data, name):
    """ntdll.so with the CPU brand string `name` in place of cpuid's. (the file offset of this code is its address in Wine's build)"""
    name = name.encode("ascii")
    assert 0 < len(name) <= 43, name
    at = data.find(BRAND)
    assert at >= 0 and data.find(BRAND, at + 1) < 0, "the cpuid brand code isn't in this ntdll.so exactly once"
    end = at + 9 + struct.unpack_from("<b", data, at + 8)[0]   # (the jbe's target)
    assert 0 < end - at < 400, (at, end)
    store = data.find(b"\x89\x05", data.find(b"\x0f\xa2", at + 9, end), end)   # (mov %eax, brand+0(%rip): the first dword of the buffer)
    assert store > 0
    buf = store + 6 + struct.unpack_from("<i", data, store + 2)[0]
    words = -(-(len(name) + 1) // 4)
    assert words * 10 <= end - at, "the name doesn't fit the code it replaces"
    code = b""
    chunk = name.ljust(words * 4, b"\0")
    for i in range(words):
        here = at + len(code)
        code += b"\xc7\x05" + struct.pack("<i", buf + 4 * i - (here + 10)) + chunk[4 * i:4 * i + 4]
    return data[:at] + code.ljust(end - at, b"\x90") + data[end:]


# NtQuerySystemInformation(SystemBasicInformation): "sysinfo(&si)" and, as bytes, totalram * mem_unit (Wine's PhysicalPages: what
# GlobalMemoryStatusEx and WMI's TotalPhysicalMemory answer, not /proc/meminfo's MemTotal): "mov -0x18(%rbp),%eax; imul -0x60(%rbp),%rax;
# cmp $0xfff,%rax; ja +0x30" becomes "movabs bytes,%rax; jmp the same ja target".
TOTALRAM = bytes.fromhex("8b45e8" "480faf45a0" "483dff0f0000" "7730")


def patch_ram(data, ram_kb):
    at = data.find(TOTALRAM)
    assert at >= 0 and data.find(TOTALRAM, at + 1) < 0, "Wine's physical memory code isn't in this ntdll.so exactly once"
    code = b"\x48\xb8" + struct.pack("<Q", ram_kb * 1024) + bytes([0xeb, 0x34])   # (the ja's target is at+16+0x30; the jmp ends at at+12)
    return data[:at] + code.ljust(len(TOTALRAM), b"\x90") + data[at + len(TOTALRAM):]


def meminfo(real, ram_kb):
    """/proc/meminfo's text with MemTotal the account's (and MemAvailable and MemFree no more than it)."""
    out = []
    for line in real.splitlines():
        m = re.match(r"(MemTotal|MemFree|MemAvailable):\s+(\d+) kB", line)
        if m:
            kb = ram_kb if m.group(1) == "MemTotal" else min(int(m.group(2)), ram_kb)
            line = f"{m.group(1) + ':':<16}{kb:>8} kB"
        out.append(line)
    return "\n".join(out) + "\n"


LAYER = "VK_LAYER_MM_gpu_name"
LAYER_JSON = {"file_format_version": "1.1.2", "layer": {
    "name": LAYER, "type": "GLOBAL", "library_path": "/etc/opt/vklayer/libVkLayer_mm_gpu_name.so", "api_version": "1.3.0",
    "implementation_version": "1", "description": "one made-up graphics card name",
    "functions": {"vkNegotiateLoaderLayerInterfaceVersion": "vkNegotiateLoaderLayerInterfaceVersion"}}}


def write_layer(folder, gpu):
    """folder (bound at /etc/opt/vklayer inside): the layer's library, its manifest and the name."""
    os.makedirs(folder, exist_ok=True)
    src = os.path.join(os.path.dirname(os.path.abspath(__file__)), "vk_name_layer.c")
    so = os.path.join(folder, "libVkLayer_mm_gpu_name.so")
    subprocess.run(["gcc", "-shared", "-fPIC", "-O2", "-o", so + ".tmp", src], check=True)
    os.replace(so + ".tmp", so)
    put(os.path.join(folder, "layer.json"), json.dumps(LAYER_JSON), "w")
    put(os.path.join(folder, "name"), gpu[:255] + "\n", "w")


def cpuinfo(real, cpu):
    """/proc/cpuinfo's text with every "model name" the account's."""
    return re.sub(r"(?m)^(model name\s*:).*$", lambda m: f"{m.group(1)} {cpu}", real)


def write(d, hw, ntdll, real_meminfo, real_cpuinfo):
    """The account's files below its identity folder d: wine/x86_64-unix/ntdll.so, meminfo, cpuinfo, vklayer/, each only for the
    values set (a file from an earlier start with a value since cleared is removed: sandbox.sh binds what is there)."""
    cpu, ram, gpu = hw.get("cpu"), hw.get("ram_kb"), hw.get("gpu")
    ntdll_out = os.path.join(d, "wine/x86_64-unix/ntdll.so")
    for f in (ntdll_out, os.path.join(d, "cpuinfo"), os.path.join(d, "meminfo")):
        if os.path.exists(f):
            os.remove(f)
    shutil.rmtree(os.path.join(d, "vklayer"), ignore_errors=True)
    if (cpu or ram) and os.path.exists(ntdll):
        data = open(ntdll, "rb").read()
        if cpu:
            data = patch_brand(data, cpu)
        if ram:
            data = patch_ram(data, ram)
        os.makedirs(os.path.dirname(ntdll_out), exist_ok=True)
        put(ntdll_out, data, "wb")
    if cpu:
        put(os.path.join(d, "cpuinfo"), cpuinfo(real_cpuinfo, cpu), "w")
    if ram:
        put(os.path.join(d, "meminfo"), meminfo(real_meminfo, ram), "w")
    if gpu:
        write_layer(os.path.join(d, "vklayer"), gpu)


def put(path, content, mode):
    with open(path + ".tmp", mode) as f:
        f.write(content)
    os.replace(path + ".tmp", path)


if __name__ == "__main__":
    if len(sys.argv) != 5:
        sys.exit(__doc__)
    folder, ntdll, mem, cpu = sys.argv[1:]
    write(folder, json.load(open(os.path.join(folder, "identity.json"))).get("hw") or {}, ntdll, open(mem).read(), open(cpu).read())
