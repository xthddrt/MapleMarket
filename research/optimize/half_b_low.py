"""half_b.py with the old constant per-sale shares 25% and 35% (code review 4.1: this file was a copy of half_b.py;
it now only runs it with those selling models).

    .venv/bin/python research/optimize/half_b_low.py      (= half_b.py --fills 25%,35%)
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import half_b  # noqa: E402

if __name__ == "__main__":
    half_b.main(["--fills", "25%,35%"])
