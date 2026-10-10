"""One-off (2026-10-09): re-key review/feedback.json by what was reviewed instead of by row id.

Feedback was keyed by row ids: rooms by crawl ("crawl12"), shops by scan id, sales by sale id, quotes by
listing id. Each PC numbers its own rows (desk1's crawl 15 is channel 1 room 1, desk2's is room 2), the
central server has its own, and sale ids change on every sales rebuild, so feedback.json (in git, shared
by the PCs) put notes on the wrong room. The review page now keys feedback by channel, room and visit time
(review_server.room_key etc.), and old keys no longer match anything.

Each old key is looked up in this PC's database and renamed when what the entry saved matches (a room's
"room", a sale's or quote's "item" and "seller"). Keys the other PC saved can't be looked up here: those
in --other-rev's copy of review/feedback.json are moved unchanged under "legacy_<machine>_<section>".
Any other key that doesn't match is kept unchanged under "legacy_unresolved_<section>". Nothing is
dropped; --write keeps the old file as feedback.json.before-rekey.

On desk2 on 2026-10-09: crawl3..crawl13 are desk2's; crawl15..crawl20, sale 1222 and quote 6444 are
desk1's, from the committed file (saved on desk1 on 2026-10-08):

    python review/migrate_feedback_keys.py --other-rev HEAD --other-machine desk1            (dry run)
    python review/migrate_feedback_keys.py --other-rev HEAD --other-machine desk1 --write

desk1, once it has pulled that file (its own keys are then under legacy_desk1_*), against its own market.db:

    python review/migrate_feedback_keys.py --this-machine desk1            (dry run; then --write)
"""
import argparse
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys

CODE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, CODE)
import review_server as rs   # noqa: E402

SECTIONS = ("rooms", "shops", "sales", "quotes")


def other_keys(rev, path):
    """{section: set of keys} in the other PC's copy of the file: a git revision's, or a file's."""
    if path:
        with open(path, encoding="utf-8-sig") as f:
            other = json.load(f)
    else:
        out = subprocess.run(["git", "-C", CODE, "show", f"{rev}:review/feedback.json"],
                             capture_output=True, text=True, encoding="utf-8", check=True).stdout
        other = json.loads(out)
    return {s: set(other.get(s) or {}) for s in SECTIONS}


def same(a, b):
    return (a or "").lower() == (b or "").lower()


def new_key(db, section, key, entry):
    """(the key it should have, None) or (None, why not)."""
    if section == "rooms":
        m = re.fullmatch(r"crawl(\d+)", key)
        if not m:
            return None, "not an old key"
        c = db.execute("SELECT channel, room, started_at FROM crawls WHERE id = ?", (int(m.group(1)),)).fetchone()
        if c is None:
            return None, "no such crawl here"
        if "room" in entry and entry["room"] != c["room"]:
            return None, f"saved for room {entry['room']}, crawl {m.group(1)} here is room {c['room']}"
        return rs.room_key(c["channel"], c["room"], c["started_at"]), None
    if not key.isdigit():
        return None, "not an old key"
    if section == "shops":
        s = db.execute("SELECT channel, room, scanned_at, seller FROM scans WHERE id = ?", (int(key),)).fetchone()
        if s is None:
            return None, "no such scan here"
        return rs.scan_key(s["channel"], s["room"], s["scanned_at"], s["seller"]), None
    if section == "sales":
        r = db.execute("SELECT s.kind, s.channel, s.room, s.seen_at, s.seller, s.item_name, l.position FROM sales s "
                       "LEFT JOIN listings l ON l.id = s.listing_id WHERE s.id = ?", (int(key),)).fetchone()
        if r is None:
            return None, "no such sale here"
        key_of = rs.sale_key(r["kind"], r["channel"], r["room"], r["seen_at"], r["seller"], r["position"])
    else:
        r = db.execute("SELECT s.channel, s.room, s.scanned_at, s.seller, l.item_name, l.position FROM listings l "
                       "JOIN scans s ON s.id = l.scan_id WHERE l.id = ?", (int(key),)).fetchone()
        if r is None:
            return None, "no such listing here"
        key_of = rs.listing_key(r["channel"], r["room"], r["scanned_at"], r["seller"], r["position"])
    # sale ids change on every rebuild, and ids are per machine: only when it's what was reviewed
    if not (same(entry.get("item"), r["item_name"]) and same(entry.get("seller"), r["seller"])):
        return None, f"saved for {entry.get('item')!r} of {entry.get('seller')!r}, here it's {r['item_name']!r} of {r['seller']!r}"
    return key_of, None


def migrate(fb, db, other, machine, this_machine=None):
    """The re-keyed feedback, and what happened to each old key. this_machine: also re-key the keys the other
    PC's run moved to legacy_<this_machine>_<section> (this PC's, when its file came from the other PC)."""
    out, log = dict(fb), []
    for section in SECTIONS:
        entries = fb.get(section) or {}
        kept = {}
        mine = f"legacy_{this_machine}_{section}"
        if this_machine and fb.get(mine):
            left = {}
            for key, entry in fb[mine].items():
                key2, why = new_key(db, section, key, entry)
                if key2 is None or key2 in entries or key2 in kept:
                    left[key] = entry
                    log.append(f"{mine} {key}: {why or key2 + ' is taken already'}; left there")
                else:
                    kept[key2] = entry
                    log.append(f"{mine} {key} -> {section} {key2}")
            if left:
                out[mine] = left
            else:
                del out[mine]
        for key, entry in entries.items():
            if key in other.get(section, ()):
                out.setdefault(f"legacy_{machine}_{section}", {})[key] = entry
                log.append(f"{section} {key}: {machine}'s (in the other copy), moved to legacy_{machine}_{section}")
                continue
            key2, why = new_key(db, section, key, entry)
            if key2 is None and why == "not an old key":
                kept[key] = entry
            elif key2 is None:
                out.setdefault(f"legacy_unresolved_{section}", {})[key] = entry
                log.append(f"{section} {key}: {why}; moved to legacy_unresolved_{section}")
            elif key2 in entries or key2 in kept:
                out.setdefault(f"legacy_unresolved_{section}", {})[key] = entry
                log.append(f"{section} {key}: -> {key2} is taken already; moved to legacy_unresolved_{section}")
            else:
                kept[key2] = entry
                log.append(f"{section} {key} -> {key2}")
        if section in fb or kept:
            out[section] = kept
    return out, log


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--feedback", default=rs.FEEDBACK, help="the feedback file (default: this PC's)")
    ap.add_argument("--db", default=rs.DB_PATH, help="the database its ids belong to (default: this PC's)")
    ap.add_argument("--other-rev", help="git revision whose review/feedback.json holds the other PC's keys")
    ap.add_argument("--other-file", help="or: a file holding them")
    ap.add_argument("--other-machine", default="other", help="the other PC's name, for the legacy sections")
    ap.add_argument("--this-machine", help="this PC's name: also re-key its keys that the other PC's run moved to "
                                           "legacy_<this machine>_<section>")
    ap.add_argument("--write", action="store_true", help="rewrite the file (default: only print the result)")
    args = ap.parse_args(argv)
    with open(args.feedback, encoding="utf-8") as f:
        fb = json.load(f)
    other = other_keys(args.other_rev, args.other_file) if args.other_rev or args.other_file else {}
    db = sqlite3.connect(f"file:{args.db}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    out, log = migrate(fb, db, other, args.other_machine, args.this_machine)
    print("\n".join(log) or "nothing to re-key")
    if not args.write:
        print(json.dumps(out, indent=1, ensure_ascii=False))
        print("(dry run: add --write to save)")
        return
    shutil.copy2(args.feedback, args.feedback + ".before-rekey")
    tmp = args.feedback + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1, ensure_ascii=False)
    os.replace(tmp, args.feedback)
    print(f"saved {args.feedback} (the old one: {args.feedback}.before-rekey)")


if __name__ == "__main__":
    main()
