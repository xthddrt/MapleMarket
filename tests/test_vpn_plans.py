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
srv.shutdown()

bad = 0
for name, got, want in checks:
    good = got == want
    bad += not good
    print(("ok  " if good else "FAIL"), name, "" if good else f"(got {got!r}, want {want!r})")
print("FAILURES:", bad)
