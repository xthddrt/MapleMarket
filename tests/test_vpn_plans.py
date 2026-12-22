"""Which Mysterium plan each PC's VPN tunnel is signed in to (owner, 2026-12-10: "build something that our server or website
knows this and its in the pc tab"): vpn_plans.py's fingerprint, its reading of `vpn_netns.sh plans`, the display a tunnel is
for; the server's store, the owner's plan names and the PCs tab's view, over HTTP with the site's password. Temp folder."""
import base64
import json
import os
import sys
import tempfile
import threading
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TMP = tempfile.mkdtemp(prefix="mm_vpn_plans_")
os.environ["MARKET_ROOT"] = TMP
os.environ["MARKET_DB"] = os.path.join(TMP, "central.db")
os.environ["MARKET_VPN_PLANS"] = os.path.join(TMP, "vpn_plans.json")
import vpn_plans  # noqa: E402
import central_server as cs  # noqa: E402

checks = []


def jwt(claims):
    enc = lambda d: base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip("=")  # noqa: E731
    return f"{enc({'alg': 'RS256'})}.{enc(claims)}.c2ln"


a1, a2 = jwt({"sub": "acct-1", "exp": 1}), jwt({"sub": "acct-1", "exp": 2, "sessionHandle": "other"})
checks.append(("fingerprint: one account, the same on every sign-in; 8 hex digits",
               (vpn_plans.fingerprint(a1) == vpn_plans.fingerprint(a2), len(vpn_plans.fingerprint(a1))), (True, 8)))
checks.append(("fingerprint: another account, another plan", vpn_plans.fingerprint(jwt({"sub": "acct-2"})) != vpn_plans.fingerprint(a1), True))
checks.append(("fingerprint: not a token, or no sub: none", (vpn_plans.fingerprint("x"), vpn_plans.fingerprint(jwt({"exp": 1}))), (None, None)))
checks.append(("fingerprint: never the token itself", "acct-1" in vpn_plans.fingerprint(a1) or a1[:20] in vpn_plans.fingerprint(a1), False))

checks.append(("parse: plans lines; junk and set-aside names left out",
               vpn_plans.parse("mm7 0326ac65 1\nmm5 - 0\nmm9 ? 0\nmm7.old x 1\nmm8 1f0ba701 0 extra\n"),
               [{"ns": "mm7", "plan": "0326ac65", "connected": True}, {"ns": "mm5", "plan": "-", "connected": False},
                {"ns": "mm9", "plan": "?", "connected": False}]))

home = tempfile.mkdtemp()
for n, m in (("7", "linux-home-2-F"), ("12", "linux-home-2-J"), ("sales-backup-20261205", "x")):
    os.makedirs(os.path.join(home, f"MapleMarket-{n}"))
    json.dump({"machine": m}, open(os.path.join(home, f"MapleMarket-{n}", "config.local.json"), "w"))
checks.append(("machines: tunnel mm<N> is display :N's checkout's machine", vpn_plans.machines(home),
               {"mm7": "linux-home-2-F", "mm12": "linux-home-2-J"}))
# (owner, 2026-12-16: "make sure pc tab reflects it"): the displays on this PC's own line, by home_line.py
json.dump({"machine": "linux-home-2-J", "vpn_netns": False, "scraper_home_line": "owner, 2026-12-16: words"},
          open(os.path.join(home, "MapleMarket-12", "config.local.json"), "w"))
os.makedirs(os.path.join(home, "MapleMarket-9"))
json.dump({"machine": "linux-home-2-I", "vpn_netns": False},   # (a scraper without the owner's words: its VPN)
          open(os.path.join(home, "MapleMarket-9", "config.local.json"), "w"))
checks.append(("own_line: a scraper the owner allowed; not one with vpn_netns false alone, not a VPN display",
               vpn_plans.own_line(home), ["linux-home-2-J"]))

# the server: two PCs' reports, the fullest plan first, signed-out tunnels apart, a PC's next report replaces its last
cs.PC_NAMES.update({"t-a7": "pc-A :7", "t-a8": "pc-A :8", "t-b5": "pc-B :5"})
cs.put_vpn_plans({"host": "pc-a", "machine": "t-a7", "tunnels": [
    {"ns": "mm7", "plan": "aaaaaaaa", "connected": True, "machine": "t-a7"},
    {"ns": "mm8", "plan": "bbbbbbbb", "connected": False, "machine": "t-a8"},
    {"ns": "mm6", "plan": "-", "connected": False, "machine": None},
    {"ns": "bad", "plan": "aaaaaaaa", "connected": True}]})
cs.put_vpn_plans({"host": "pc-b", "machine": "t-b5", "tunnels": [{"ns": "mm5", "plan": "aaaaaaaa", "connected": True, "machine": "t-b5"}]})
v = cs.vpn_plans_view()
checks.append(("view: plans fullest first, lines = signed-in tunnels, connected counted",
               [(p["plan"], p["lines"], p["connected"]) for p in v["plans"]], [("aaaaaaaa", 2, 2), ("bbbbbbbb", 1, 0)]))
checks.append(("view: a tunnel shows its display's PCs-tab name", [t["pc"] for t in v["plans"][0]["tunnels"]], ["pc-A :7", "pc-B :5"]))
checks.append(("view: signed out holds no line, listed apart", [(t["pc"], t["ns"]) for t in v["signed_out"]], [("no display", "mm6")]))
checks.append(("view: 10 lines a plan", v["lines"], 10))
cs.put_vpn_plans({"host": "pc-b", "machine": "t-b5", "tunnels": [{"ns": "mm5", "plan": "bbbbbbbb", "connected": True, "machine": "t-b5"}]})
checks.append(("a PC's next report replaces its last (pc-b moved to the other plan)",
               sorted((p["plan"], p["lines"]) for p in cs.vpn_plans_view()["plans"]), [("aaaaaaaa", 1), ("bbbbbbbb", 2)]))
try:
    cs.put_vpn_plans({"host": "a b/c", "tunnels": []})
    bad_host = False
except ValueError:
    bad_host = True
checks.append(("a report without a proper host name is refused", bad_host, True))
cs.PC_NAMES.update({"t-w6": "pc-W :6"})
cs.put_vpn_plans({"host": "pc-w", "machine": "t-w6", "tunnels": [{"ns": "mm6", "plan": "aaaaaaaa", "connected": False,
                                                                  "machine": "t-w6"}], "own_line": ["t-w6", 5, ""]})
checks.append(("view: a PC's displays on its own line, by PCs-tab name; junk left out",
               [(o["pc"], o["host"]) for o in cs.vpn_plans_view()["own_line"]], [("pc-W :6", "pc-w")]))
cs.put_vpn_plans({"host": "pc-w", "machine": "t-w6", "tunnels": []})
checks.append(("... its next report without them: none", cs.vpn_plans_view()["own_line"], []))

# over HTTP: a PC's report with the token; the owner's name for a plan and the view with the site's password, not without
cs.TOKEN = "tok"
import review_server  # noqa: E402
review_server.PASSWORD = "pw"
srv = cs.ThreadingHTTPServer(("127.0.0.1", 0), cs.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
url = f"http://127.0.0.1:{srv.server_port}"
auth = "Basic " + base64.b64encode(b"owner:pw").decode()


def call(method, path, body=None, headers=None):
    req = urllib.request.Request(url + path, data=None if body is None else json.dumps(body).encode(), method=method,
                                 headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        return e.code, None


checks.append(("HTTP: a PC's report needs the token",
               (call("POST", "/api/vpn/plans", {"host": "pc-c", "tunnels": []})[0],
                call("POST", "/api/vpn/plans", {"host": "pc-c", "machine": "m", "tunnels": [{"ns": "mm9", "plan": "cccccccc", "connected": True}]},
                     {"Authorization": "Bearer tok"})[0]), (401, 200)))
checks.append(("HTTP: naming a plan needs the site's password",
               (call("POST", "/api/vpn/plan_name", {"plan": "aaaaaaaa", "name": "Plan one"})[0],
                call("POST", "/api/vpn/plan_name", {"plan": "aaaaaaaa", "name": "  Plan   one "}, {"Authorization": auth})[0],
                call("POST", "/api/vpn/plan_name", {"plan": "not-hex", "name": "x"}, {"Authorization": auth})[0]), (401, 200, 400)))
st, body = call("GET", "/api/vpn/plans", headers={"Authorization": auth})
checks.append(("HTTP: the view, with the plan's name", (st, {p["plan"]: p["name"] for p in body["plans"]}),
               (200, {"bbbbbbbb": None, "aaaaaaaa": "Plan one", "cccccccc": None})))
checks.append(("HTTP: the view needs the site's password", call("GET", "/api/vpn/plans")[0], 401))
call("POST", "/api/vpn/plan_name", {"plan": "aaaaaaaa", "name": ""}, {"Authorization": auth})
checks.append(("an empty name removes it", {p["plan"]: p["name"] for p in cs.vpn_plans_view()["plans"]}.get("aaaaaaaa"), None))
# each account's own limit (owner, 2026-12-12: "sallyliu is 15 limit and richardzhangg is 10 limit ... i will increase the 10
# limit to 15 soon"): set on the tab, a name left as it is; a bad one refused
lim = lambda: {p["plan"]: (p["name"], p["limit"]) for p in cs.vpn_plans_view()["plans"]}   # noqa: E731
call("POST", "/api/vpn/plan_name", {"plan": "aaaaaaaa", "name": "Plan one"}, {"Authorization": auth})
checks.append(("HTTP: a plan's limit set on the tab, its name kept; not a number, 0 or over 100: refused",
               ([call("POST", "/api/vpn/plan_name", {"plan": "aaaaaaaa", "limit": v}, {"Authorization": auth})[0]
                 for v in ("15", "x", 0, 101)], lim()["aaaaaaaa"], lim()["bbbbbbbb"]),
               ([200, 400, 400, 400], ("Plan one", 15), (None, 10))))
call("POST", "/api/vpn/plan_name", {"plan": "aaaaaaaa", "limit": ""}, {"Authorization": auth})
checks.append(("... an empty limit: back to the default", lim()["aaaaaaaa"], ("Plan one", 10)))
srv.shutdown()

# the two accounts by their fingerprints, and the split: 20 to the Minis (two sign-ins a Mini), 5 to the HOME PCs, none
# to WORK ("the 25 limit is split between the 20 running mini-pc waylands and 5 for the two home scrapers. the work pc will
# run without vpn ip address for now")
R, S = "1f0ba701", "0326ac65"
cs._vpn_plans_write({"hosts": {}, "names": {}, "limits": {}})
cs.PC_NAMES.update({"t-m1a": "mini-1", "t-m1b": "mini-1.1", "t-m3a": "mini-3.1", "t-m3b": "mini-3.2", "t-h": "home-1-D",
                    "t-w": "work-1.1"})
cs.put_vpn_plans({"host": "m1", "machine": "t-m1a", "tunnels": [{"ns": "mm5", "plan": R, "connected": True, "machine": "t-m1a"},
                                                                  {"ns": "mm6", "plan": R, "connected": False, "machine": "t-m1b"}]})
cs.put_vpn_plans({"host": "m3", "machine": "t-m3a", "tunnels": [{"ns": "mm6", "plan": R, "connected": True, "machine": "t-m3a"},
                                                                  {"ns": "mm7", "plan": "-", "connected": False, "machine": "t-m3b"}]})
cs.put_vpn_plans({"host": "h1", "machine": "t-h", "tunnels": [{"ns": "mm7", "plan": R, "connected": True, "machine": "t-h"},
                                                                {"ns": "mm9", "plan": S, "connected": False, "machine": "t-h"}]})
cs.put_vpn_plans({"host": "w1", "machine": "t-w", "tunnels": [{"ns": "mm5", "plan": R, "connected": True, "machine": "t-w"}]})
checks.append(("the accounts by fingerprint: richardzhangg 10, sallyliu 15", lim(), {R: ("richardzhangg", 10), S: ("sallyliu", 15)}))
cs.name_vpn_plan({"plan": R, "limit": 4})
v = cs.vpn_plans_view()
P = {p["plan"]: p for p in v["plans"]}
checks.append(("connected now, and with every Mini's sign-ins connected (its two live displays) the rest as now",
               (P[R]["connected"], P[R]["limit"], P[R]["at_plan"], P[S]["connected"], P[S]["at_plan"]), (4, 4, 5, 0, 0)))
checks.append(("the split: Minis, HOME, WORK connected against their shares",
               [(b["key"], b["connected"], b["share"]) for b in v["budget"]],
               [("minis", 2, 20), ("home", 1, 5), ("work", 1, 0), ("other", 0, 0)]))
checks.append(("a Mini's sign-ins and their accounts, a signed-out tunnel not one", [(m["mini"], m["signins"], m["plans"]) for m in v["minis"]],
               [("mini-1", 2, ["richardzhangg", "richardzhangg"]), ("mini-3", 1, ["richardzhangg"])]))
checks.append(("what's left: the account that can't hold the Minis' second displays and what to move off it, WORK over its "
               "share, the Minis short of a sign-in", v["todo"],
               ["richardzhangg: with every Mini on two live displays it needs 5 of its 4: move home-1-D mm7, work-1.1 mm5 to another plan",
                "WORK: 1 connected, 0 in the split (no VPN for now, or a test on sallyliu, 1 over: the owner's call)",
                "Minis with fewer than 2 sign-ins (one for each live display, once on three accounts): mini-3",
                "Minis with both sign-ins on one account, one to the other account: mini-1 (richardzhangg)"]))
cs.put_vpn_plans({"host": "m1", "machine": "t-m1a", "tunnels": [{"ns": "mm5", "plan": R, "connected": True, "machine": "t-m1a"},
                                                                  {"ns": "mm6", "plan": R, "connected": True, "machine": "t-m1b"}]})
checks.append(("... over its limit now: said first", cs.vpn_plans_view()["todo"][0], "richardzhangg: 5 connected, over its 4"))
checks.append(("which share a display draws on, by its PCs-tab name",
               [cs.vpn_group(n) for n in ("mini-1.2", "mini-10", "home-2-C", "home-2.1-buyer", "work-1.1.1", "no display", None)],
               ["minis", "minis", "home", "home", "work", "other", "other"]))

# an account being left (owner, 2026-12-21: "we are migrating all richardzhangg VPN connections to physics11rz and its now 15")
N = "3faab233"
m = cs.vpn_plans_view()["moves"]
checks.append(("the move: old and new account by name, the new one's 15, nothing moved yet",
               [(x["from_name"], x["to_name"], x["to_limit"], len(x["moved"]), len(x["left"]) > 0) for x in m],
               [("richardzhangg", "physics11rz", 15, 0, True)]))
n_left = len(m[0]["left"])
cs.put_vpn_plans({"host": "m1", "machine": "t-m1a", "tunnels": [{"ns": "mm5", "plan": N, "connected": True, "machine": "t-m1a"},
                                                                  {"ns": "mm6", "plan": R, "connected": True, "machine": "t-m1b"}]})
m = cs.vpn_plans_view()["moves"][0]
checks.append(("... a sign-in moved: off the old account's list, on the new one's",
               (len(m["left"]), [t["ns"] for t in m["moved"]]), (n_left - 1, ["mm5"])))

bad = 0
for name, got, want in checks:
    good = got == want
    bad += not good
    print(("ok  " if good else "FAIL"), name, "" if good else f"(got {got!r}, want {want!r})")
print("FAILURES:", bad)
