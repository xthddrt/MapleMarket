"""fair_item: a run's points for sales uploaded late never draw the fair line back in time (2430045, 2026-12-06)."""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import fair_item  # noqa: E402


class FairLineForward(unittest.TestCase):
    def test_late_points_drawn_at_the_newest_time_before_them(self):
        with tempfile.TemporaryDirectory() as out:
            os.makedirs(os.path.join(out, "item")); os.makedirs(os.path.join(out, "hist"))
            runs = [{"r": 1, "f": [[100, 10, 9, 11], [200, 12, 11, 13]], "s": []},
                    {"r": 2, "f": [[150, 15, 14, 16], [300, 16, 15, 17]], "s": []}]   # (150: a sale uploaded late)
            with open(os.path.join(out, "hist", "7.jsonl"), "w") as fh:
                fh.write("".join(json.dumps(r) + "\n" for r in runs))
            with open(os.path.join(out, "item", "7.json"), "w") as fh:
                json.dump({"r": 2, "generated_ms": 1, "key": "7", "name": "x"}, fh)
            d = fair_item.assemble(out, "7", asks=False)
            self.assertEqual([p[0] for p in d["fair"]], [100, 200, 200, 300])
            self.assertEqual([p[1] for p in d["fair"]], [10, 12, 15, 16])
            self.assertEqual([p[0] for p in fair_item.line_since(out, "7", 0)], [100, 200, 200, 300])
            self.assertEqual([p[0] for p in fair_item.trim(d, 250)["fair"]], [200, 300])


if __name__ == "__main__":
    unittest.main()
