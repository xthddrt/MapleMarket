"""tools/identity_digest.py compare: a value on displays of two PCs is a repeat; one display's own values, and the same
value twice on one display, are not (owner, 2026-12-20: "check that all Wayland's sandbox is unique and not repeated").

    python tests/test_identity_digest.py      ends with FAILURES: n
"""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import identity_digest as idg  # noqa: E402


def pc(name, *displays):
    return json.dumps({"pc": name, "displays": [{"display": n, "machine": f"{name}-{n}", "values": v} for n, v in displays]})


def run(*lines):
    f = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
    f.write("some chat text first\n" + "\n".join(lines) + "\n")
    f.close()
    return idg.compare([f.name])


checks = []
code, out = run(pc("a", ("5", {"mac": ["m1"], "mntemp": ["t1"]}), ("6", {"mac": ["m2"], "mntemp": ["t2"]})),
                pc("b", ("5", {"mac": ["m3"], "mntemp": ["t3"], "account": ["x1", "x1"]})))
checks.append(("every value its own display's: exit 0, said so", (code, out[-1], out[0].startswith("2 PCs")),
               (0, "every value is one display's own", True)))
code, out = run(pc("a", ("5", {"mac": ["m1"]})), pc("b", ("7", {"mac": ["m1"], "machine_guid": ["g"]})))
checks.append(("one MAC on two PCs' displays: a repeat, with both places", (code, [l for l in out if l.startswith("REPEAT")]),
               (1, ["REPEAT mac m1: a:5 (a-5), b:7 (b-7)"])))
d = idg.digest()
checks.append(("this PC's digest: its name and a list of displays (read only)",
               (isinstance(d["pc"], str), isinstance(d["displays"], list)), (True, True)))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f": got {got}, want {want}"))
print(f"FAILURES: {bad}")
sys.exit(1 if bad else 0)
