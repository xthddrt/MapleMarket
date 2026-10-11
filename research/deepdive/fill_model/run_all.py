"""Run every step of the fill-model lens in order (caches go to ./cache; delete it to rebuild from research.db).

    /Users/sallyliu/MapleMarket/.venv/bin/python run_all.py
"""
import runpy

for step in ("book.py", "concurrency.py", "hazard.py", "calibrate.py", "choice.py", "logit_calib.py", "item_table.py"):
    print(f"\n######## {step}")
    runpy.run_path(step, run_name="__main__")
