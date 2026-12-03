#!/usr/bin/env python3
"""Every game display on this PC walled off from every other (owner, 2026-12-02: "each new sandbox and wayland display should
have a full completely walled off and separate everything. so there is never any overlap. so no more copying any from anything
in one to another when you create a new sandbox wayland"; "this should apply to existing 3 account one pc like home1 and home2
as well").

A display's own, all made from nothing by linux/new_display.sh: its checkout, Wine prefix, Chrome folder, sandbox state (its
accounts' identities and game marks) and VPN tunnel. A copied Wine prefix carries values made once, at the prefix's first
start, and never changed after (2026-12-02: identical in each of HOME-1's three displays, all copies of one prefix, and in
mini-4's :6, a copy of the blocked z561's):
  mntemp        C:\\ProgramData\\mntemp: 16 random bytes the game writes at its first start (one second before its anti-cheat
                installs its service)
  launcher_key  the launcher's encryption key (its Local State's os_crypt.encrypted_key, random per install)
  video_id      Wine's id for the graphics card (system.reg, ...\\Device Parameters, "VideoID"), made by wineboot
  audio_id      Wine's ids for the sound devices (user.reg, winealsa.drv\\devices, "guid")
The same value in two prefixes: one is a copy of the other, or both of a third. A copied Chrome folder carries Chrome's own
random install value (chrome_key) the same way.

The game's marks in user.reg (maple_ur, the device stamp maple_hf2 with the account number it was issued to, maple_te;
linux/sandbox_identity.py keeps each account's set) are compared across every account on this PC, and each account's identity
(linux/sandbox_identity.py: machine-id, MAC, host name, MachineGuid, board, install date) too: the same value for two accounts
links them. On prefixes built fresh, a mark the game makes the same for two accounts comes from this PC itself (its hardware),
not from a copy (owner: "if that still keeps a link of sorts, then most likely it is the hardware itself").

    python3 linux/display_walls.py                  every prefix, Chrome folder and account on this PC, and what any two
                                                    share (exit 1 if anything)
    python3 linux/display_walls.py check N PREFIX   display :N, before each start (linux/sandbox.sh); exit 0: walled off,
                                                    1: built fresh, but shares an install value with another prefix now (a
                                                    copy since): no start; 3: not built fresh (a prefix from before
                                                    2026-12-02, or a copy): rebuild it (linux/new_display.sh N --rebuild)
    python3 linux/display_walls.py birth N PREFIX [INSTALLER]
                                                    record PREFIX as :N's, built fresh now, from INSTALLER (its sha256: two
                                                    displays installed from one file are SHARED) (linux/new_display.sh)
    python3 linux/display_walls.py space            the displays this PC has against its limit, and what isn't used (sizes, last
                                                    use): what the owner may delete (linux/remove_display.sh); exit 1 when over
    python3 linux/display_walls.py others N         the displays other than :N, one a line, tab-separated: number, account,
                                                    machine, checkout, size, last use, running or stopped (linux/new_display.sh
                                                    asks of each: delete it fully, or keep it)
    python3 linux/display_walls.py checkout N       display :N's checkout: the one whose config names its prefix (exit 1: none
                                                    here); not found by number (HOME-2's ~/MapleMarket-5 is :9's)
    python3 linux/display_walls.py whose DIR        the display whose checkout DIR is (exit 1: none)

The report also checks the checkouts' configs (config_walls): a config that is a link to another checkout's, and a machine name,
Google account or Wine prefix named by two checkouts, are shared; every display's are its own.

The limit (owner, 2026-12-02: "all mini-pcs and work-pc can have at most 2 full sandbox displays. and home- can have atmost 4. so
anything that is not used needs to be deleted for storage purposes. so building a new one if you are at limit inform owner and they
can decide what to delete"): "max_displays" in the main checkout's config.local.json (~/MapleMarket), 4 on the HOME PCs, 2 when it
isn't set (the Minis and WORK). A display counts while its Wine prefix is there and a checkout's config or a display names it;
a prefix set aside by a rebuild, or one nothing names, isn't used: it only takes space until the owner has it deleted.
"""
import glob
import hashlib
import json
import os
import re
import sys
import time

HOME = os.path.expanduser("~")
TOKENS = ("mntemp", "launcher_key", "video_id", "audio_id")
MARKS = ("maple_ur", "maple_hf2", "maple_te")   # (maple_hf is one byte, 00, the same everywhere: no mark of anything)
IDENTITY = ("machine_id", "mac", "hostname", "machine_guid", "gateway_mac", "install_date")


def short(b):
    return hashlib.sha1(b if isinstance(b, bytes) else str(b).encode()).hexdigest()[:10]


def _read(path, n=None):
    try:
        with open(path, "rb") as f:
            return f.read() if n is None else f.read(n)
    except OSError:
        return None


def _json(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def reg_values(path, section_part, name):
    """Every value `name` in a Wine .reg file whose section's name (backslashes single) contains section_part."""
    data = _read(path)
    if not data:
        return []
    out, sec, key = [], None, f'"{name}"='
    for ln in data.decode("utf-8", "surrogateescape").replace("\\\n  ", "").splitlines():
        if ln.startswith("["):
            sec = ln[1:ln.rfind("]")].replace("\\\\", "\\")
        elif sec is not None and section_part in sec and ln.startswith(key):
            out.append(ln[len(key):].strip())
    return out


def install_tokens(prefix):
    """{token: set of short hashes} of the values a prefix gets once and keeps (TOKENS above); empty sets for those it lacks."""
    got = {t: set() for t in TOKENS}
    m = _read(os.path.join(prefix, "drive_c", "ProgramData", "mntemp"))
    if m:
        got["mntemp"].add(short(m))
    for ls in glob.glob(os.path.join(prefix, "drive_c", "users", "*", "AppData", "Roaming", "NexonLauncher", "Local State")):
        k = ((_json(ls) or {}).get("os_crypt") or {}).get("encrypted_key")
        if k:
            got["launcher_key"].add(short(k))
    got["video_id"] = {short(v.lower()) for v in reg_values(os.path.join(prefix, "system.reg"), "Device Parameters", "VideoID")}
    got["audio_id"] = {short(v.lower()) for v in reg_values(os.path.join(prefix, "user.reg"), "winealsa.drv\\devices", "guid")}
    return got


def chrome_key(folder):
    """A Chrome folder's own random value, made at its first start and kept (Local State's
    user_experience_metrics.limited_entropy_randomization_source; Chrome on Linux has no os_crypt key there): the same in a copy."""
    k = ((_json(os.path.join(folder, "Local State")) or {}).get("user_experience_metrics") or {}).get("limited_entropy_randomization_source")
    return short(k) if k else None


def chrome_folders():
    """{path: in use}: every display's Chrome folder (in use), and any other ~/.config/google-chrome-maple* folder (not in use: set
    aside by a rebuild, or retired). A set-aside copy counts for nothing: it no longer runs (WORK, 2026-12-02: with it counted, the
    second display rebuilt had its own Chrome folder set aside too, and lost its Google sign-in)."""
    used = {_real(chrome_folder(n)) for n in displays()}
    found = {_real(p) for p in glob.glob(os.path.join(HOME, ".config", "google-chrome-maple*")) if os.path.isdir(p)}
    return {p: p in used for p in sorted(used | found) if os.path.isdir(p)}


def chrome_shares(folder):
    """The Chrome folders in use, other than folder, with folder's install value: copies of it, or it of them."""
    k = chrome_key(folder)
    return [m for m, used in chrome_folders().items() if used and m != _real(folder) and k and chrome_key(m) == k] if k else []


def chrome_folder(n):
    return os.path.join(HOME, ".config", "google-chrome-maple" + ("" if str(n) == "5" else f"-{n}"))


def state_folder(n):
    return os.path.join(HOME, ".config", f"maple-sandbox-{n}")


def _real(p):
    return os.path.realpath(os.path.expanduser(p))


MAIN = os.path.join(HOME, "MapleMarket")   # (the PC's own checkout: its code, .venv and PC-wide config; a display's on old PCs)


def configs():
    """{checkout: {"config": its config.local.json, "link": where it points when it's a link to another checkout's}} of every
    checkout in the home folder (~/*/config.local.json)."""
    out = {}
    for cfg in sorted(glob.glob(os.path.join(HOME, "*", "config.local.json"))):
        out[_real(os.path.dirname(cfg))] = {"config": _json(cfg) or {},
                                             "link": _real(cfg) if os.path.islink(cfg) else None}
    return out


def displays():
    """{n: {state, prefix, chrome, account, checkout, machine}} of every display with a sandbox state folder here; prefix from
    STATE/prefix (linux/sandbox.sh writes it at each start), else from the checkout whose config names the display's last
    account; checkout: the one whose config names that prefix."""
    by_account, by_prefix = {}, {}
    for co, c in configs().items():
        c = c["config"]
        if c.get("wine_prefix"):
            by_account.setdefault((c.get("google_account") or "").strip().lower(), _real(c["wine_prefix"]))
            by_prefix.setdefault(_real(c["wine_prefix"]), (co, c))
    out = {}
    for st in sorted(glob.glob(os.path.join(HOME, ".config", "maple-sandbox-*"))):
        n = st.rsplit("-", 1)[-1]
        if not n.isdigit():
            continue
        p = (_read(os.path.join(st, "prefix")) or b"").decode().strip()
        acct = (_read(os.path.join(st, "google_account")) or b"").decode().strip().lower()
        prefix = _real(p) if p else by_account.get(acct)
        co, c = by_prefix.get(prefix, (None, {}))
        out[n] = {"state": st, "prefix": prefix, "chrome": chrome_folder(n), "account": acct or (c.get("google_account") or ""),
                  "checkout": co, "machine": c.get("machine") or ""}
    return out


def prefixes():
    """{path: in use} of every Wine prefix on this PC: the ones a checkout's config or a display names (in use), and any other
    ~/.wine-nexon* folder (not in use: retired, or set aside by a rebuild)."""
    used = {_real(c["wine_prefix"]) for cfg in glob.glob(os.path.join(HOME, "*", "config.local.json"))
            for c in [_json(cfg) or {}] if c.get("wine_prefix")}
    used |= {d["prefix"] for d in displays().values() if d["prefix"]}
    found = {_real(p) for p in glob.glob(os.path.join(HOME, ".wine-nexon*")) if os.path.isdir(os.path.join(p, "drive_c"))}
    return {p: p in used for p in sorted(used | found) if os.path.isdir(p)}


def shares(prefix, others):
    """[(other prefix, [tokens they have the same])]"""
    mine, out = install_tokens(prefix), []
    for o in others:
        if _real(o) == _real(prefix):
            continue
        theirs = install_tokens(o)
        same = [t for t in TOKENS if mine[t] & theirs[t]]
        if same:
            out.append((o, same))
    return out


def read_birth(state):
    return _json(os.path.join(state, "prefix-birth.json"))


def write_birth(n, prefix, state=None, installer=None):
    """The birth record; with the installer the launcher came from, its sha256: two displays installed from one file show
    (report: each display downloads its own since 2026-12-03, as two downloads differed in their bytes)."""
    state = state or state_folder(n)
    os.makedirs(state, mode=0o700, exist_ok=True)
    t = install_tokens(_real(prefix))
    rec = {"display": int(n), "prefix": _real(prefix), "made": time.strftime("%Y-%m-%d %H:%M:%S"), "by": "linux/new_display.sh",
           "video_id": sorted(t["video_id"]), "audio_id": sorted(t["audio_id"])}
    if installer and os.path.isfile(installer):
        h = hashlib.sha256()
        with open(installer, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        rec["installer_sha256"] = h.hexdigest()
    with open(os.path.join(state, "prefix-birth.json.tmp"), "w") as f:
        json.dump(rec, f, indent=1)
    os.replace(os.path.join(state, "prefix-birth.json.tmp"), os.path.join(state, "prefix-birth.json"))
    return rec


def born_fresh(state, prefix):
    """(True, why) when STATE's birth record is this prefix's: the same path and the same Wine ids it was born with."""
    b = read_birth(state)
    if not b:
        return False, "no birth record: not built by linux/new_display.sh (a prefix from before 2026-12-02, or a copy)"
    if _real(b.get("prefix", "")) != _real(prefix):
        return False, f"its birth record is for {b.get('prefix')}, not this prefix"
    t = install_tokens(_real(prefix))
    born = set(b.get("video_id") or []) | set(b.get("audio_id") or [])
    if born and not born & (t["video_id"] | t["audio_id"]):
        return False, "the prefix at this path isn't the one built there (its Wine ids changed: replaced by another since)"
    return True, f"built fresh {b.get('made')}"


# ---- the game's marks and the identities, per account

def _reg_bytes(value):
    """A .reg value (after '=') as bytes: hex lists decoded, anything else as written."""
    v = value.replace("\\\n  ", "").replace("\\\n", "").strip()
    m = re.match(r"hex(?:\([0-9a-f]+\))?:(.*)$", v, re.S)
    if m:
        try:
            return bytes(int(x, 16) for x in re.split(r"[,\s]+", m.group(1)) if x)
        except ValueError:
            return v.encode()
    return v.encode()


def marks_from_lines(sets):
    """{name: bytes} from sandbox_identity's {name: [lines]} (markers.json, or read_markers of a user.reg)."""
    out = {}
    for name, lines in (sets or {}).items():
        text = "".join(lines)
        if "=" in text:
            out[name] = _reg_bytes(text.split("=", 1)[1])
    return out


def stamp_account(b):
    """The account number a device stamp (maple_hf2) was issued to, or None: its bytes halved spell, backwards,
    'yyyymmdd/hhmmss|<account number>|<id>|'."""
    try:
        parts = "".join(chr(c // 2) for c in b)[::-1].split("|")
    except (TypeError, ValueError):
        return None
    return parts[1] if len(parts) > 2 and parts[1].isdigit() else None


def _live_marks(prefix):
    if not prefix or not os.path.exists(os.path.join(prefix, "user.reg")):
        return {}
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import sandbox_identity as si
    return marks_from_lines(si.read_markers(os.path.join(prefix, "user.reg")))


def accounts():
    """[{display, account, marks, identity}] for every account folder of every display here (STATE/id/<account>); the account
    that ran last on a display gets the marks its prefix holds now (the newest), the others their saved set."""
    out = []
    for n, d in displays().items():
        owner = (_read(os.path.join(d["state"], "marker-owner")) or b"").decode().strip()
        for folder in sorted(glob.glob(os.path.join(d["state"], "id", "*"))):
            acct = os.path.basename(folder)
            ident = _json(os.path.join(folder, "identity.json"))
            if ident is None and not os.path.exists(os.path.join(folder, "markers.json")):
                continue
            marks = marks_from_lines(_json(os.path.join(folder, "markers.json")))
            if acct == owner:
                marks = _live_marks(d["prefix"]) or marks
            out.append({"display": n, "account": acct, "marks": marks, "identity": ident or {}})
    return out


def account_links(accts):
    """[(account a, account b, what)] for every two different accounts with a mark or an identity value the same."""
    out = []
    for i, a in enumerate(accts):
        for b in accts[i + 1:]:
            if a["account"] == b["account"]:
                continue   # (one account on two displays of this PC: its own values, the same on purpose)
            same = [m for m in MARKS if len(a["marks"].get(m, b"")) >= 4 and a["marks"].get(m) == b["marks"].get(m)]
            sa, sb = stamp_account(a["marks"].get("maple_hf2", b"")), stamp_account(b["marks"].get("maple_hf2", b""))
            if sa and sa == sb and "maple_hf2" not in same:
                same.append("maple_hf2 (a stamp issued to the same account number)")
            same += [f"identity {k}" for k in IDENTITY if a["identity"].get(k) and a["identity"].get(k) == b["identity"].get(k)]
            if same:
                out.append((a, b, same))
    return out


def label(acct):
    return (acct[:4] + "…") if acct and acct != "default" else (acct or "?")


# ---- the two commands

def check(n, prefix):
    """(exit code, lines) for display :n about to start on prefix; see the header."""
    n, prefix = str(n), _real(prefix)
    state = state_folder(n)
    lines, code = [], 0
    fresh, why = born_fresh(state, prefix)
    others = [p for p in prefixes() if p != prefix]
    copied = shares(prefix, others)
    for other, same in copied:
        lines.append(f":{n}'s prefix has the same {', '.join(same)} as {other}: one is a copy of the other")
    for m in chrome_shares(chrome_folder(n)):
        lines.append(f":{n}'s Chrome folder has the same install value as {m}: one is a copy of the other")
    accts = accounts()
    mine = {a["account"] for a in accts if a["display"] == n}
    for a, b, same in account_links(accts):
        if a["account"] in mine or b["account"] in mine:
            both_fresh = all(born_fresh(state_folder(x["display"]), displays()[x["display"]]["prefix"] or "")[0] for x in (a, b))
            lines.append(f"accounts {label(a['account'])} (:{a['display']}) and {label(b['account'])} (:{b['display']}) have the same "
                         + ", ".join(same) + (": both prefixes built fresh, so the game made it from this PC itself (its hardware)"
                                               if both_fresh else ""))
    if not fresh:
        code = 3
        lines.insert(0, f":{n}'s prefix {prefix} isn't walled off: {why}. Rebuild it: linux/new_display.sh {n} --rebuild")
    elif copied:
        code = 1
        lines.insert(0, f"no start: :{n}'s prefix was built fresh but now shares install values with another prefix (a copy since)")
    else:
        lines.insert(0, f":{n}'s prefix {prefix}: {why}, shares no install value with any other prefix here")
    return code, lines


def report():
    """(exit code, lines) for every prefix, Chrome folder and account here."""
    ps, ds = prefixes(), displays()
    by_prefix = {d["prefix"]: n for n, d in ds.items() if d["prefix"]}
    lines, bad = [], 0
    for p, used in ps.items():
        n = by_prefix.get(p)
        fresh = born_fresh(state_folder(n), p) if n else (False, "no display")
        lines.append(f"{p}  " + (f":{n}" if n else "-") + ("" if used else " (not in use)")
                     + (f"  built fresh {read_birth(state_folder(n)).get('made')}" if fresh[0] else "  NOT built fresh"))
    seen = set()
    for p in ps:
        for other, same in shares(p, [q for q in ps if q != p]):
            pair = tuple(sorted((p, other)))
            if pair in seen:
                continue
            seen.add(pair)
            live = ps[p] and ps[other]
            bad += live
            lines.append(f"{'SHARED' if live else 'shared'}  {p} and {other}: the same {', '.join(same)}"
                         + ("" if live else " (one not in use)"))
    keys, cf = {}, chrome_folders()
    for m in cf:
        k = chrome_key(m)
        if k:
            keys.setdefault(k, []).append(m)
    for k, ms in keys.items():
        if len(ms) > 1:
            live = sum(cf[m] for m in ms) > 1
            bad += live
            lines.append(f"{'SHARED' if live else 'shared'}  Chrome folders {', '.join(ms)}: the same install value"
                         + ("" if live else " (not more than one in use)"))
    for a, b, same in account_links(accounts()):
        bad += 1
        lines.append(f"LINKED  {label(a['account'])} (:{a['display']}) and {label(b['account'])} (:{b['display']}): the same {', '.join(same)}")
    for n, d in ds.items():
        ex = _json(os.path.join(d["state"], "exit-region.json")) or {}
        if ex.get("ip") and not ex.get("no_vpn"):
            for m, e in ds.items():
                ey = _json(os.path.join(e["state"], "exit-region.json")) or {}
                if m > n and ey.get("ip") == ex["ip"] and not ey.get("no_vpn"):
                    bad += 1
                    lines.append(f"SHARED  :{n} and :{m} were last on the same VPN exit")
    walls, notes = config_walls()
    bad += len(walls)
    lines += walls + notes
    # (the installer each display's launcher came from: one file for two is shared; displays built before 2026-12-03 used the
    #  PC-wide copy and have no record of it: a note where there is more than one display)
    live = {n: read_birth(d["state"]) for n, d in sorted(ds.items(), key=lambda kv: int(kv[0])) if d["prefix"] and ps.get(d["prefix"])}
    by_file = {}
    for n, b in live.items():
        if b and b.get("installer_sha256"):
            by_file.setdefault(b["installer_sha256"], []).append(n)
        elif b and len(live) > 1:
            lines.append(f"note    :{n} was built from no installer of its own on record (before 2026-12-03 every display here used one "
                         f"PC-wide copy): rebuild it for its own download (linux/NEW_PC_SETUP.md part 6)")
    for h, ns in by_file.items():
        if len(ns) > 1:
            bad += 1
            lines.append(f"SHARED  {' and '.join(':' + n for n in ns)} were installed from one installer file ({h[:10]}): each display "
                         "downloads its own")
    lines.append("nothing shared" if not bad else f"{bad} shared or linked")
    return (1 if bad else 0), lines


LEGACY_INSTALLER = os.path.join(HOME, ".cache", "maple-market", "NexonLauncherSetup.exe")   # (one for every display, until
# 2026-12-03: each display downloads its own now, linux/new_display.sh)


def config_walls():
    """([SHARED lines], [notes]) of the checkouts' configs: a config that is a link to another checkout's (one config for two
    displays), one machine name, Google account or Wine prefix named by two checkouts; notes: the PC's main checkout used as a
    display's too, and the PC-wide installer copy of before 2026-12-03."""
    cs, shared, notes = configs(), [], []
    for co, c in cs.items():
        if c["link"]:
            shared.append(f"SHARED  {co}/config.local.json is a link to {c['link']}: one config for two checkouts")
    for key, what in (("machine", "machine name"), ("google_account", "Google account"), ("wine_prefix", "Wine prefix")):
        by = {}
        for co, c in cs.items():
            if c["link"]:
                continue
            v = (c["config"].get(key) or "").strip()
            if v:
                by.setdefault(_real(v) if key == "wine_prefix" else v.lower(), []).append(co)
        for v, cos in by.items():
            if len(cos) > 1:
                shown = label(v) if key == "google_account" else v
                shared.append(f"SHARED  the {what} {shown} in {', '.join(cos)}: each display has its own")
    live = lambda co: os.path.isdir(_real(cs[co]["config"].get("wine_prefix") or "/nonexistent"))   # noqa: E731
    others = [co for co in cs if co != _real(MAIN) and live(co)]
    if _real(MAIN) in cs and live(_real(MAIN)) and others:
        notes.append(f"note    {MAIN} is a display's checkout and the PC's own (its code, .venv and PC-wide config): "
                     "a display built since 2026-12-03 has a checkout of its own, ~/MapleMarket-N")
    if os.path.exists(LEGACY_INSTALLER):
        notes.append(f"unused  {LEGACY_INSTALLER}: one installer for every display, from before 2026-12-03 (each display "
                     f"downloads its own now): rm {LEGACY_INSTALLER}")
    return shared, notes


def running(n, checkout=None):
    """Display :n in use now: its sandbox, its X server, or a runner or keeper working in its checkout."""
    import subprocess
    pid = (_read(os.path.join(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}", f"maple-sandbox-{n}", "pid"))
           or b"").decode().strip()
    if pid.isdigit() and os.path.exists(f"/proc/{pid}"):
        return True
    ps = subprocess.run(["ps", "-eo", "pid=,args="], capture_output=True, text=True).stdout.splitlines()
    for line in ps:
        p, _, args = line.strip().partition(" ")
        if re.match(rf"^\S*Xwayland :{n}( |$)", args):
            return True
        if checkout and re.search(r"task_runner\.py|keep_runner\.sh", args):
            try:
                if os.path.realpath(f"/proc/{p}/cwd") == _real(checkout):
                    return True
            except OSError:
                pass
    return False


def checkout_of(n):
    """Display :n's checkout: the one whose config names its prefix (STATE/prefix, written at each start). None when no checkout
    here names it. Not ~/MapleMarket-N by its number: on HOME-2 ~/MapleMarket-5 is :9's, and :5 runs in ~/MapleMarket."""
    d = displays().get(str(n))
    return d["checkout"] if d else None


def whose(checkout):
    """The number of the display whose prefix this checkout's config names, or None (no config, no prefix, or no display's)."""
    c = (configs().get(_real(checkout)) or {}).get("config") or {}
    if not c.get("wine_prefix"):
        return None
    p = _real(c["wine_prefix"])
    return next((n for n, d in sorted(displays().items(), key=lambda kv: int(kv[0])) if d["prefix"] == p), None)


def others(n):
    """The displays on this PC other than :n, for linux/new_display.sh's question (delete each fully, or keep it): number,
    account, machine name, checkout, the prefix's size and last use, running now."""
    out = []
    for m, d in sorted(displays().items(), key=lambda kv: int(kv[0])):
        if m == str(n):
            continue
        p = d["prefix"] if d["prefix"] and os.path.isdir(d["prefix"]) else None
        out.append({"n": m, "account": d["account"] or "-", "machine": d["machine"] or "-", "checkout": d["checkout"] or "-",
                    "size": gb(size(p)) if p else "no prefix", "last_used": last_used(p) if p else "-",
                    "running": running(m, d["checkout"])})
    return out


DEFAULT_MAX_DISPLAYS = 2   # (the Minis and WORK; the HOME PCs set "max_displays": 4)


def max_displays():
    c = _json(os.path.join(HOME, "MapleMarket", "config.local.json")) or {}
    try:
        return int(c.get("max_displays") or DEFAULT_MAX_DISPLAYS)
    except (TypeError, ValueError):
        return DEFAULT_MAX_DISPLAYS


def size(path):
    """Bytes under path (du), 0 when it can't be read."""
    import subprocess
    try:
        out = subprocess.run(["du", "-sb", path], capture_output=True, text=True, timeout=600).stdout.split()
        return int(out[0]) if out else 0
    except (OSError, ValueError, subprocess.SubprocessError):
        return 0


def gb(b):
    return f"{b / 1e9:.1f} GB"


def last_used(path):
    """When the prefix (or folder) was last written by a program in it: its newest registry file, else the folder itself."""
    ts = [os.path.getmtime(os.path.join(path, f)) for f in ("user.reg", "system.reg", "Local State") if os.path.exists(os.path.join(path, f))]
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(max(ts) if ts else os.path.getmtime(path)))


def displays_in_use():
    """{prefix: display number or None}: the prefixes that count against the limit."""
    by_prefix = {d["prefix"]: n for n, d in displays().items() if d["prefix"]}
    return {p: by_prefix.get(p) for p, used in prefixes().items() if used}


def space():
    """(exit code, lines): the displays against the limit, and every prefix and Chrome folder nothing uses, with sizes."""
    used, limit = displays_in_use(), max_displays()
    lines = [f"displays: {len(used)} of at most {limit} on this PC (max_displays)" + ("  OVER THE LIMIT" if len(used) > limit else "")]
    for p, n in used.items():
        lines.append(f"  in use   :{n or '?'}  {p}  {gb(size(p))}, last used {last_used(p)}")
    unused = [p for p, u in prefixes().items() if not u] + [m for m, u in chrome_folders().items() if not u]
    total = 0
    for p in unused:
        b = size(p)
        total += b
        lines.append(f"  unused   {p}  {gb(b)}, last used {last_used(p)}")
    if unused:
        lines.append(f"unused: {gb(total)}. Not deleted here: the owner decides (linux/remove_display.sh; a display's set-asides: "
                     "linux/remove_display.sh N --set-asides)")
    return (1 if len(used) > limit else 0), lines


def main(argv):
    if len(argv) == 4 and argv[1] == "check":
        code, lines = check(argv[2], argv[3])
    elif len(argv) in (4, 5) and argv[1] == "birth":
        rec = write_birth(argv[2], argv[3], installer=argv[4] if len(argv) == 5 else None)
        code, lines = 0, [f":{rec['display']}'s prefix {rec['prefix']} recorded as built fresh {rec['made']}"]
    elif len(argv) == 2 and argv[1] == "space":
        code, lines = space()
    elif len(argv) == 3 and argv[1] == "others":
        code, lines = 0, ["\t".join([o["n"], o["account"], o["machine"], o["checkout"], o["size"], o["last_used"],
                                     "running" if o["running"] else "stopped"]) for o in others(argv[2])]
    elif len(argv) == 3 and argv[1] in ("checkout", "whose"):
        got = checkout_of(argv[2]) if argv[1] == "checkout" else whose(argv[2])
        code, lines = (0, [got]) if got else (1, [])
    elif len(argv) == 1:
        code, lines = report()
    else:
        print(__doc__.split("\n\n")[-1], file=sys.stderr)
        return 2
    print("\n".join(lines))
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv))
