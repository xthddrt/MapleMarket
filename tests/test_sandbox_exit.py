"""linux/sandbox_exit.py: the sandbox follows the LIVE VPN exit (owner, 2026-11-22: "fix the region and time zone to follow the live exit").
Offline: canned answers in place of the lookups from inside the VPN namespace.

    python tests/test_sandbox_exit.py      ends with FAILURES: n
"""
import io
import json
import os
import sys
import tempfile
from contextlib import redirect_stderr, redirect_stdout

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "linux"))
import sandbox_exit as se  # noqa: E402

checks = []
TRACE = "fl=123f45\nh=1.1.1.1\nip=38.135.12.34\nts=1795380000.123\nvisit_scheme=https\nuag=curl/8.5.0\ncolo=YYZ\nloc=CA\ntls=TLSv1.3\n"
GEO = 'jsonFeed({"country":"CA","state":"ON","stateName":"Ontario","continent":"NA"});'


def answers(trace=TRACE, geo=GEO):
    """A stand-in for fetch(): a string is the answer, an Exception is raised."""
    def get(n, url):
        a = trace if url == se.TRACE else geo
        if isinstance(a, Exception):
            raise a
        return a
    return get


def raises(f, exc):
    try:
        f()
    except exc as e:
        return type(e).__name__
    return "no error"


# the parsers
checks.append(("trace: the IP and the country", se.parse_trace(TRACE), ("38.135.12.34", "CA")))
checks.append(("trace: no ip is unusable", raises(lambda: se.parse_trace("loc=CA\n"), se.Unavailable), "Unavailable"))
checks.append(("trace: a page that isn't the answer is unusable", raises(lambda: se.parse_trace("<html>blocked</html>"), se.Unavailable), "Unavailable"))
checks.append(("trace: an IPv6 exit is read too", se.parse_trace("ip=2001:db8::1\nloc=DE\n"), ("2001:db8::1", "DE")))
checks.append(("geo: OneTrust's jsonFeed wrapper", se.parse_geo(GEO), ("CA", "ON")))
checks.append(("geo: plain JSON, lower case, with no state (a country without regions)", se.parse_geo('{"country":"gb","state":null}'), ("GB", "")))
checks.append(("geo: junk, an error page, no country or a country that isn't two letters",
               [raises(lambda t=t: se.parse_geo(t), se.Unavailable) for t in ("", "Access denied", '{"state":"ON"}', 'jsonFeed({"country":"Canada"});')], ["Unavailable"] * 4))
checks.append(("mask: only the first two parts of an address", (se.mask("38.135.12.34"), se.mask("2001:db8::1")), ("38.135.x.x", "2001:x")))

# the lookup: both answers, a disagreement, a region lookup that failed, no IP
checks.append(("probe: the live exit", se.probe(6, answers()), {"ip": "38.135.12.34", "country": "CA", "state": "ON"}))
p = se.probe(6, answers(geo='{"country":"US","state":"NY"}'))
checks.append(("probe: the two lookups disagree on the country: no region (a country can't be trusted from one of them)", (p["ip"], p["country"], "disagree" in p["why"]), ("38.135.12.34", None, True)))
p = se.probe(6, answers(geo=se.Unavailable("geolocation.onetrust.com: timed out")))
checks.append(("probe: region lookup down: the IP stays, the reason is kept", (p["ip"], p["country"], p["state"], "timed out" in p["why"]), ("38.135.12.34", None, None, True)))
checks.append(("probe: the exit IP can't be read: unavailable", raises(lambda: se.probe(6, answers(trace=se.Unavailable("1.1.1.1: timed out"))), se.Unavailable), "Unavailable"))

# what the start uses: live; the recorded one only for the same IP; else refused
OLD = {"ip": "38.135.12.34", "country": "CA", "state": "BC", "region": "CA;BC", "zone": "America/Los_Angeles"}
down = answers(geo=se.Unavailable("geolocation.onetrust.com: timed out"))
checks.append(("resolve: the live answer wins over a recorded one", se.resolve(6, OLD, answers())["state"], "ON"))
r = se.resolve(6, OLD, down)
checks.append(("resolve: region lookup down, same exit IP as recorded: the recorded region", (r["country"], r["state"], "recorded" in r["source"]), ("CA", "BC", True)))
checks.append(("resolve: region lookup down and another IP than recorded: refused", raises(lambda: se.resolve(6, {**OLD, "ip": "174.115.1.2"}, down), se.Refused), "Refused"))
checks.append(("resolve: region lookup down and nothing recorded: refused", (raises(lambda: se.resolve(6, None, down), se.Refused), raises(lambda: se.resolve(6, {"region": "CA;ON"}, down), se.Refused)), ("Refused", "Refused")))
checks.append(("resolve: the exit IP can't be read: refused even with a record", raises(lambda: se.resolve(6, OLD, answers(trace=se.Unavailable("x"))), se.Refused), "Refused"))
try:
    se.resolve(6, {**OLD, "ip": "174.115.1.2"}, down)
except se.Refused as e:
    checks.append(("resolve: the refusal says what was recorded and what is live, without full addresses", ("174.115.x.x" in str(e), "38.135.x.x" in str(e), "12.34" in str(e)), (True, True, False)))

# the command: zone and region out, files in, refusal with status 1 and nothing else changed
with tempfile.TemporaryDirectory() as t:
    state, prefix = os.path.join(t, "state"), os.path.join(t, "prefix")
    os.makedirs(state)
    os.makedirs(prefix)
    open(os.path.join(prefix, "user.reg"), "w").write('[Control Panel\\\\International\\\\Geo] 1\n"Name"="US"\n"Nation"="244"\n')
    rec = os.path.join(state, "exit-region.json")

    def run(get):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            rc = se.main(["6", state, prefix], get)
        return rc, out.getvalue(), err.getvalue()

    rc, out, err = run(answers())
    st = json.load(open(rec))
    checks.append(("main: live exit: zone and region printed, status 0", (rc, out), (0, "America/Toronto CA;ON\n")))
    checks.append(("main: exit-region.json has the live IP and region", (st["ip"], st["region"], st["zone"], st["country"], st["state"]), ("38.135.12.34", "CA;ON", "America/Toronto", "CA", "ON")))
    checks.append(("main: the zone file and Wine's country follow it", (open(os.path.join(state, "timezone")).read(), '"Name"="CA"' in open(os.path.join(prefix, "user.reg")).read()), ("America/Toronto\n", True)))
    checks.append(("main: the log line has no full address", ("38.135.x.x" in err, "12.34" in err), (True, False)))
    st["jars"] = ["/x/Cookies"]
    json.dump(st, open(rec, "w"))
    rc, out, err = run(down)
    checks.append(("main: region lookup down, same IP: the recorded region, status 0, the cookie cleaner's keys kept", (rc, out, json.load(open(rec))["jars"]), (0, "America/Toronto CA;ON\n", ["/x/Cookies"])))
    before = open(rec).read()
    rc, out, err = run(answers(trace=TRACE.replace("38.135.12.34", "24.66.9.9"), geo=se.Unavailable("down")))
    checks.append(("main: region lookup down and a new IP: refused (status 1, a message, nothing printed or changed)", (rc, out, "can't be read" in err, open(rec).read() == before), (1, "", True, True)))
    rc, out, err = run(answers(trace=se.Unavailable("1.1.1.1: timed out")))
    checks.append(("main: no exit IP: refused", (rc, out, "can't be read" in err), (1, "", True)))
    rc, out, err = run(answers(trace=TRACE.replace("loc=CA", "loc=FR"), geo='{"country":"FR","state":"75"}'))
    checks.append(("main: an exit in a country with no zone is refused, not sent to UTC", (rc, out, "no time zone" in err, open(os.path.join(state, "timezone")).read()), (1, "", True, "America/Toronto\n")))
    rc, out, err = run(answers(trace=TRACE.replace("38.135.12.34", "24.66.9.9"), geo='{"country":"CA","state":"BC"}'))
    checks.append(("main: the exit moved to British Columbia: its zone and region (Vancouver's clock, a name Wine has)", (rc, out), (0, "America/Los_Angeles CA;BC\n")))

fails = 0
for name, got, want in checks:
    ok = got == want
    fails += not ok
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"  (got {got!r}, want {want!r})"))
print(f"FAILURES: {fails}" if fails else f"all {len(checks)} checks pass; FAILURES: 0")
sys.exit(1 if fails else 0)
