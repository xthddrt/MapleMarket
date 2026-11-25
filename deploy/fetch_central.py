"""Download a copy of the central database (everything every scraping PC has uploaded) to
central/central.db, taken as a consistent snapshot on the server first. Needs the server's SSH key
(~/.ssh/maple-lightsail.pem).

    python deploy/fetch_central.py
    python deploy/fetch_central.py --delta [--also central/research.db]   # only the rows added since the last fetch
                                              # (seconds, not a minute; anything unexpected: the whole copy, as without it)
    python deploy/fetch_central.py --images   # also the uploaded screenshots, to central/images/<machine>/
                                              # (not this PC's own: its captures/ has them; for verify_central.py)

Open central/central.db with any SQLite tool, or run the review page on it locally:
    PowerShell: $env:MARKET_ROOT="central"; python central_server.py --port 8765
"""
import gzip
import json
import os
import shlex
import shutil
import socket
import sqlite3
import subprocess
import sys
import time

HOST = os.environ.get("MM_SERVER_HOST", "maplestory-market.com")   # (localhost: the refresh run on the server itself, deploy/setup_refresh_server.py)   # (by name: the server moved from 99.79.85.228 to 16.55.71.78, 2026-11-12, and the fixed address went nowhere)
KEY = os.path.expanduser(os.environ.get("MM_SSH_KEY") or os.path.join("~", ".ssh", "maple-lightsail.pem"))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEST = os.path.join(ROOT, "central", "central.db")
OPS_DEST = os.path.join(ROOT, "central", "ops.db")   # buy orders, channel claims
MONEY_DEST = os.path.join(ROOT, "central", "money.db")   # the money accounts' swaps (each side's posted stock, costs)
SSH = ["-i", KEY, "-o", "StrictHostKeyChecking=accept-new"]
WHOLE = DEST + ".whole"   # (its time: when the whole file was last copied; --delta copies it whole again after WHOLE_EVERY_H)


# ---- only what's new (owner, 2026-11-22: the refresh in a minute). The tables only grow: between two copies an hour apart
# no row of scans, listings, sales, crawls or crawl_shops had changed, 16,595 of 3.3 M listings were new. So the server
# sends the rows above this copy's last row of each table, from one read transaction, with what this copy must then
# agree on, or nothing is kept and the whole copy is fetched as before:
#   - every table: its last row; a table under BIG rows: its count too (a row removed anywhere shows)
#   - SUMS over the small tables the prices read (a scan excluded or put in another session, a crawl or a shop's
#     outcome written later: all show). Not over listings, origin and sales: reading them took the server 64 + 20 of
#     the fetch's 92 s. A sale is never changed, it is taken out and worked out again under a new id (the count shows
#     it); a listing changes after its scan only by a correction or a removal,
#   - and those are written down: TRACKS, the tables that record them. One that differs from this copy's: the whole copy.
# And the whole copy at least once a day (WHOLE_EVERY_H), whatever these say.
WHOLE_MAX = 50_000    # a table with other columns than here is sent whole up to this many rows
BIG = 1_000_000
WHOLE_EVERY_H = 24
TRACKS = ("corrections", "deleted", "auto_exclusions", "sales_rules")
SUMS = {
    "scans": "SELECT MAX(scanned_at), COUNT(excluded), TOTAL(complete), TOTAL(session_id) FROM scans",
    "crawls": "SELECT TOTAL(shops_found), TOTAL(shops_logged), TOTAL(finished_all), MAX(started_at) FROM crawls",
    "crawl_shops": "SELECT TOTAL(crawl_id), TOTAL(x), TOTAL(y), TOTAL(scan_id), TOTAL(length(outcome)) FROM crawl_shops",
}
# A table's newest rows are still written for a while (a room's crawl row when the crawl ends, a shop's outcome in it, a
# scan's session when its sales are worked out): the last AGAIN rows of this copy are sent again with the new ones.
AGAIN = {"listings": 20_000, "origin": 20_000, "crawl_shops": 30_000}
AGAIN_ROWS = 5_000    # (every other table)
LEFT_OUT = ("pc_log",)   # the PCs' own activity log: the server trims it row by row, nothing here reads it; the whole copy brings it
REMOTE_DELTA = r'''
import gzip, json, os, shutil, sqlite3, sys, tempfile
a = json.loads(sys.argv[1])
fd, path = tempfile.mkstemp(prefix="mm_delta_", suffix=".db", dir="/tmp")
os.close(fd)
os.remove(path)
try:
    src = sqlite3.connect("file:%s?mode=ro" % a["db"], uri=True, isolation_level=None)
    src.execute("ATTACH DATABASE 'file:%s?mode=rwc' AS d" % path)
    src.execute("BEGIN")                      # (one read transaction: every table as of the same moment)
    meta = {}
    for (t,) in src.execute("SELECT name FROM main.sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'").fetchall():
        cols = [r[1] for r in src.execute("PRAGMA main.table_info(%s)" % t)]
        m = {"cols": cols}
        m["min"] = src.execute("SELECT MIN(rowid) FROM main.%s" % t).fetchone()[0]   # (each alone: asked together,
        m["max"] = src.execute("SELECT MAX(rowid) FROM main.%s" % t).fetchone()[0]   #  SQLite reads the whole table)
        m["n"] = None if (m["max"] or 0) > a["big"] else src.execute("SELECT COUNT(*) FROM main.%s" % t).fetchone()[0]
        if t in a["left_out"]:
            m["how"] = "left out"
        elif a["last"].get(t) is not None and a["cols"].get(t) == cols:
            src.execute("CREATE TABLE d.%s AS SELECT rowid AS _row, * FROM main.%s WHERE rowid > ?" % (t, t), (a["last"][t],))
            m["how"] = "new"
        elif m["n"] is not None and m["n"] <= a["whole_max"]:
            src.execute("CREATE TABLE d.%s AS SELECT rowid AS _row, * FROM main.%s" % (t, t))
            m["how"] = "whole"
        else:
            m["how"] = "none"
        meta[t] = m
    sums = {k: list(src.execute(q).fetchone()) for k, q in a["sums"].items()}
    src.execute("CREATE TABLE d._meta (j TEXT)")
    src.execute("INSERT INTO d._meta VALUES (?)", (json.dumps({"tables": meta, "sums": sums, "last": a["last"]}),))
    src.execute("COMMIT")
    src.close()
    with open(path, "rb") as f, gzip.GzipFile(fileobj=sys.stdout.buffer, mode="wb", compresslevel=1) as z:
        shutil.copyfileobj(f, z, 1 << 20)
finally:
    for p in (path, path + "-journal"):
        if os.path.exists(p):
            os.remove(p)
'''


def _tables(con):
    return {t: [r[1] for r in con.execute(f"PRAGMA main.table_info({t})")] for (t,) in con.execute(
        "SELECT name FROM main.sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'").fetchall()}


def _apply_delta(dest, delta):
    """The server's new rows (the file delta) into dest, in one transaction; raises, dest as it was, unless dest then
    agrees with the server on every table's count and ids and on SUMS. Returns the rows added."""
    con = sqlite3.connect(dest, isolation_level=None)
    try:
        con.execute("ATTACH DATABASE ? AS d", (delta,))
        meta = json.loads(con.execute("SELECT j FROM d._meta").fetchone()[0])
        have, added = _tables(con), 0
        for t in TRACKS:   # (a correction, a removal, an exclusion since the last fetch: older rows changed with it)
            if t in have and t in meta["tables"] and meta["tables"][t]["how"] != "left out":
                names = ", ".join(have[t])
                if meta["last"].get(t) or (con.execute(f"SELECT {names} FROM main.{t} ORDER BY rowid").fetchall()
                                           != con.execute(f"SELECT {names} FROM d.{t} ORDER BY _row").fetchall()):
                    raise RuntimeError(f"table {t} changed: rows read before may have changed with it")
        con.execute("BEGIN IMMEDIATE")
        try:
            for t, m in meta["tables"].items():
                if m["how"] == "left out":
                    continue
                if have.get(t) != m["cols"]:
                    raise RuntimeError(f"table {t}: other columns here than on the server")
                if m["how"] == "none":
                    raise RuntimeError(f"table {t}: {m['n']} rows, too many to send whole, and not the columns here")
                if m["how"] == "whole":
                    con.execute(f"DELETE FROM main.{t}")
                else:   # (the rows sent again, and anything above them)
                    con.execute(f"DELETE FROM main.{t} WHERE rowid > ?", (meta["last"][t],))
                # (each row under the server's own row number: the next fetch asks for the rows above this copy's last)
                names = ", ".join(m["cols"])
                added += con.execute(f"INSERT INTO main.{t} (rowid, {names}) SELECT _row, {names} FROM d.{t}"
                                     if "id" not in m["cols"] else f"INSERT INTO main.{t} ({names}) SELECT {names} FROM d.{t}").rowcount
                if m["how"] == "new" and m.get("min") is not None:   # (a log the server trims from its start: pc_log)
                    con.execute(f"DELETE FROM main.{t} WHERE rowid < ?", (m["min"],))
                top = con.execute(f"SELECT MAX(rowid) FROM main.{t}").fetchone()[0]
                n = None if m["n"] is None else con.execute(f"SELECT COUNT(*) FROM main.{t}").fetchone()[0]
                if (n, top) != (m["n"], m.get("max")):
                    raise RuntimeError(f"table {t}: {n} rows to row {top} here, {m['n']} to {m.get('max')} on the server")
            for k, q in SUMS.items():
                mine = list(con.execute(q.replace(" FROM ", " FROM main.")).fetchone())
                if mine != meta["sums"][k]:
                    raise RuntimeError(f"{k}: a row changed in place (sums {mine} here, {meta['sums'][k]} on the server)")
            con.execute("COMMIT")
        except BaseException:
            con.execute("ROLLBACK")
            raise
        return added
    finally:
        con.close()


def same_rows(a, b):
    """True when the two files hold the same rows as far as _apply_delta checks: every table's last row, the count of
    each under BIG rows, SUMS. (refresh_scalp.py: research.db needn't be copied again from central.db.)"""
    try:
        got = []
        for path in (a, b):
            con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
            try:
                st = {}
                for t in sorted(_tables(con)):
                    if t in LEFT_OUT:
                        continue
                    top = con.execute(f"SELECT MAX(rowid) FROM {t}").fetchone()[0]
                    st[t] = (top, None if (top or 0) > BIG else con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0])
                st["sums"] = {k: list(con.execute(q).fetchone()) for k, q in SUMS.items()}
                got.append(st)
            finally:
                con.close()
        return got[0] == got[1]
    except sqlite3.Error:
        return False


def _delta(dests):
    """The rows the server has gained since DEST's last fetch, into DEST and every file of dests at the same state;
    returns (rows added, the files brought up to date). Raises when it can't be done that way (the caller copies it all)."""
    if not os.path.exists(DEST):
        raise RuntimeError("no copy yet")
    age_h = (time.time() - os.path.getmtime(WHOLE)) / 3600 if os.path.exists(WHOLE) else None
    if age_h is None or age_h > WHOLE_EVERY_H:
        raise RuntimeError("no whole copy on record" if age_h is None else f"the last whole copy is {age_h:.0f} h old")
    con = sqlite3.connect(f"file:{DEST}?mode=ro", uri=True)
    try:
        cols = _tables(con)
        last = {t: 0 if t in TRACKS else   # (those whole: compared row for row)
                max((con.execute(f"SELECT MAX(rowid) FROM {t}").fetchone()[0] or 0) - AGAIN.get(t, AGAIN_ROWS), 0) for t in cols}
    finally:
        con.close()
    args = {"db": "/srv/market/data/central.db", "last": last, "cols": cols, "whole_max": WHOLE_MAX, "sums": SUMS,
            "left_out": list(LEFT_OUT), "big": BIG}
    r = subprocess.run(["ssh", *SSH, "-o", "ConnectTimeout=20", f"ubuntu@{HOST}", "sudo python3 - " + shlex.quote(json.dumps(args))],
                       input=REMOTE_DELTA.encode(), stdout=subprocess.PIPE, check=True, timeout=300)
    delta = DEST + ".delta"
    try:
        with open(delta, "wb") as out:
            out.write(gzip.decompress(r.stdout))
        added = _apply_delta(DEST, delta)
        done = [DEST]
        for d in dests:   # (a frozen copy of the same data: brought along, so it needn't be copied whole again)
            try:
                _apply_delta(d, delta)
                done.append(d)
            except Exception as e:   # noqa: BLE001  (it wasn't at DEST's state: its owner copies it as before)
                print(f"{d} not brought up to date ({e})", flush=True)
        return added, done
    finally:
        if os.path.exists(delta):
            os.remove(delta)


def main():
    os.makedirs(os.path.dirname(DEST), exist_ok=True)
    if "--delta" in sys.argv:
        also = [sys.argv[i + 1] for i, a in enumerate(sys.argv[:-1]) if a == "--also"]
        try:
            added, done = _delta(also)
            db = sqlite3.connect(f"file:{DEST}?mode=ro", uri=True)
            print(f"saved {DEST}: {added:,} new rows; {db.execute('SELECT COUNT(*) FROM scans').fetchone()[0]} shop visits, "
                  f"{db.execute('SELECT COUNT(*) FROM sales').fetchone()[0]} sales; latest visit "
                  f"{db.execute('SELECT MAX(scanned_at) FROM scans').fetchone()[0]}; up to date: "
                  f"{', '.join(os.path.basename(d) for d in done)}", flush=True)
            return 0
        except Exception as e:   # noqa: BLE001
            print(f"only-the-new-rows fetch not used ({type(e).__name__}: {e}): the whole copy", flush=True)
    if "--images" in sys.argv:
        images = os.path.join(os.path.dirname(DEST), "images")
        os.makedirs(images, exist_ok=True)
        own = None
        if os.path.exists(os.path.join(ROOT, "config.local.json")):
            own = json.load(open(os.path.join(ROOT, "config.local.json"), encoding="utf-8")).get("machine")
        listing = subprocess.run(["ssh", *SSH, f"ubuntu@{HOST}", "sudo ls /srv/market/data/images"],
                                 check=True, capture_output=True, text=True).stdout.split()
        for machine in (m for m in listing if m != own):
            print(f"screenshots of {machine}...", flush=True)
            ssh = subprocess.Popen(["ssh", *SSH, f"ubuntu@{HOST}", f"sudo tar -C /srv/market/data/images -cf - {machine}"],
                                   stdout=subprocess.PIPE)
            subprocess.run(["tar", "-C", images, "-xf", "-"], stdin=ssh.stdout, check=True)
            ssh.wait()
    try:
        _rsync("/srv/market/data/central.db", DEST)
    except Exception as e:   # noqa: BLE001  (no rsync here, e.g. Windows, or it failed: the full copy, as before)
        print(f"rsync fetch not used ({type(e).__name__}: {e}): the full copy", flush=True)
        _copy("/srv/market/data/central.db", DEST)
    open(WHOLE, "w").close()
    try:   # buy orders and channel claims (central_server's ops.db since 2026-10-15; central.db's copies stop at id 398)
        _copy("/srv/market/data/ops.db", OPS_DEST)
        n = sqlite3.connect(OPS_DEST).execute("SELECT COUNT(*), MAX(id) FROM buy_orders").fetchone()
        print(f"saved {OPS_DEST}: {n[0]} buy orders (last id {n[1]})")
    except Exception as e:   # noqa: BLE001  (the feed doesn't read it: only research on the orders)
        print(f"ops.db not copied ({type(e).__name__}: {e}); {OPS_DEST} stays as it was")
    try:   # (the store-sales analysis, research/optimize/bt_store_sales.py: swaps' posted stocks end store sessions)
        _copy("/srv/market/data/money.db", MONEY_DEST)
    except Exception as e:   # noqa: BLE001  (research only)
        print(f"money.db not copied ({type(e).__name__}: {e}); {MONEY_DEST} stays as it was")
    db = sqlite3.connect(DEST)
    latest = db.execute("SELECT MAX(scanned_at) FROM scans").fetchone()[0]
    by_machine = db.execute("SELECT machine, COUNT(*) FROM scans GROUP BY machine").fetchall()
    print(f"saved {DEST}: {db.execute('SELECT COUNT(*) FROM scans').fetchone()[0]} shop visits "
          f"({', '.join(f'{m}: {n}' for m, n in by_machine)}), "
          f"{db.execute('SELECT COUNT(*) FROM sales').fetchone()[0]} sales; latest visit {latest}")


def _machine():
    try:
        return json.load(open(os.path.join(ROOT, "config.local.json"), encoding="utf-8"))["machine"]
    except (OSError, ValueError, KeyError):
        return socket.gethostname()


def _rsync(remote, dest):
    """The same consistent copy, sent as a delta (owner, 2026-11-19: the refresh as fast as possible; 108-210 s ->
    ~30 s): the server backs remote up to a fixed file of this PC's own (two PCs fetching at once never share one),
    rsync sends only the pages that differ from dest (the last fetch). Written to a temporary file and renamed, so a
    failure leaves dest as it was. Raises when rsync isn't installed or fails (the caller falls back to _copy)."""
    if not shutil.which("rsync"):
        raise RuntimeError("rsync not installed")
    snap = f"/tmp/mm_snap_{''.join(c for c in _machine() if c.isalnum() or c in '-_')}.db"
    subprocess.run(["ssh", *SSH, f"ubuntu@{HOST}",
                    f"sudo rm -f {snap} {snap}-wal {snap}-shm && sudo python3 -c \"import sqlite3; s = sqlite3.connect("
                    f"'file:{remote}?mode=ro', uri=True); d = sqlite3.connect('{snap}'); s.backup(d); d.close()\" "
                    f"&& sudo chmod 600 {snap}"], check=True)
    for side in (dest + "-wal", dest + "-shm"):   # the old copy's: applied to the new one they corrupt it
        if os.path.exists(side):
            os.remove(side)
    subprocess.run(["rsync", "-z", "--no-whole-file", "--rsync-path=sudo rsync", "-e", " ".join(["ssh", *SSH]),
                    f"ubuntu@{HOST}:{snap}", dest], check=True)
    # (not left on the server: 1.6 GB a PC; four such files held 4.9 of its last 9 GB, 2026-11-22)
    subprocess.run(["ssh", *SSH, f"ubuntu@{HOST}", f"sudo rm -f {snap} {snap}-wal {snap}-shm"])
    for side in (dest + "-wal", dest + "-shm"):   # (opened between the two, by a reader)
        if os.path.exists(side):
            os.remove(side)


def _copy(remote, dest):
    """A consistent copy of the server's SQLite file remote at dest, in ONE backup step (owner, 2026-10-15, the feed as
    fast as possible): the sqlite3 shell's .backup copies a few pages at a time and starts again whenever the live
    database is written, 80-350 s for central.db; one step reads it in one transaction (WAL: the server's writers
    aren't blocked), ~11 s. Sent gzipped (-1: 706 -> 222 MB) as it's made, unpacked here as it comes: ~25 s, was a
    76 s scp. A cut-off stream raises: dest stays as it was."""
    tmp = dest + ".download"
    name = os.path.basename(remote)
    # (a file of its own on the server: two PCs fetching at once don't write the same copy)
    remote_cmd = (f"f=$(sudo mktemp /tmp/{name}.XXXXXX) && sudo python3 -c \"import sqlite3; s = sqlite3.connect("
                  f"'file:{remote}?mode=ro', uri=True); d = sqlite3.connect('$f'); s.backup(d); d.close()\" "
                  f"&& sudo gzip -1 -c $f; rc=$?; sudo rm -f $f; exit $rc")
    ssh = subprocess.Popen(["ssh", *SSH, f"ubuntu@{HOST}", remote_cmd], stdout=subprocess.PIPE)
    try:
        with gzip.GzipFile(fileobj=ssh.stdout) as src, open(tmp, "wb") as out:
            shutil.copyfileobj(src, out, 1 << 20)
    finally:
        ssh.stdout.close()
        if ssh.wait() != 0:
            raise RuntimeError(f"the server's copy of {name} failed (ssh exit {ssh.returncode})")
    for side in (dest + "-wal", dest + "-shm"):   # the old copy's: applied to the new one they corrupt it
        if os.path.exists(side):
            os.remove(side)
    os.replace(tmp, dest)


if __name__ == "__main__":
    sys.exit(main())
