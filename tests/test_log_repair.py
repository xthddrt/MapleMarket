"""log_repair: NUL runs left by a crash mended in place, every whole line readable again (order 5266, 2026-12-15)."""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import log_repair  # noqa: E402

d = tempfile.mkdtemp()
p = os.path.join(d, "buys.jsonl")
before = (b'{"order_id": 5265}\n' + b"\0" * 688 + b'{"order_id": 5266}\n'   # the crash's tail, the next buy after it
          + b'{"order_id": 52' + b"\0" * 5 + b'{"order_id": 5267}\n'       # a line cut short, then NULs
          + b"\0" * 3)                                                      # NULs at the end, nothing after yet
open(p, "wb").write(before)
open(os.path.join(d, "clean.jsonl"), "wb").write(b'{"a": 1}\n')
assert log_repair.repair_all(d) == {"buys.jsonl": 3}
after = open(p, "rb").read()
assert len(after) == len(before) and b"\0" not in after
with open(p, "ab") as f:
    f.write(b'{"order_id": 5268}\n')   # the next append after a mended tail
read = []
for line in open(p, encoding="utf-8"):
    try:
        read.append(json.loads(line)["order_id"])
    except ValueError:
        pass
assert read == [5265, 5266, 5267, 5268], read
assert log_repair.repair_all(d) == {}
print("FAILURES: 0")
