"""Which OCR thread settings read tooltips fastest on THIS machine? Reads saved tooltips (samples/tooltips and any
captures/*/*/tooltips) with fresh, uncached RapidOCR engines set up like shop_reader's tooltip engine, W at a time
(like STATS_POOL), for each intra-op thread count T. Reports ms per tooltip (throughput) and per read (latency).
Run it with the game open (that's how the scraper competes for the CPU).
    .venv/bin/python tools/ocr_bench.py [--n 24] [--threads 1,2,3,4,6,8] [--workers 1,2,3]
"""
import argparse, concurrent.futures as cf, glob, os, threading, time
import cv2
from rapidocr_onnxruntime import RapidOCR
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=24); ap.add_argument("--threads", default="1,2,3,4,6,8")
    ap.add_argument("--workers", default="1,2,3")
    a = ap.parse_args()
    files = sorted(glob.glob(os.path.join(ROOT, "samples", "tooltips", "*.png")))[: a.n // 2] + \
        sorted(glob.glob(os.path.join(ROOT, "captures", "*", "*", "tooltips", "*.png")))[: a.n // 2]
    imgs = [cv2.imread(f) for f in files]
    print(f"{len(imgs)} tooltips; cores: {os.cpu_count()}")
    rows = []
    for T in [int(x) for x in a.threads.split(",")]:
        for W in [int(x) for x in a.workers.split(",")]:
            local = threading.local()
            def eng():
                if getattr(local, "e", None) is None:
                    local.e = RapidOCR(use_cls=False, det_limit_type="max", det_limit_side_len=2000,
                                       intra_op_num_threads=T, inter_op_num_threads=1)
                return local.e
            def read(img):
                t = time.perf_counter(); eng()(img); return time.perf_counter() - t
            with cf.ThreadPoolExecutor(W) as ex:
                list(ex.map(read, imgs[:W]))            # warm up each worker's engine
                t0 = time.perf_counter(); lat = list(ex.map(read, imgs)); wall = time.perf_counter() - t0
            rows.append((wall / len(imgs) * 1000, T, W, sum(lat) / len(lat) * 1000))
            print(f"threads {T} x workers {W}: {wall / len(imgs) * 1000:6.0f} ms per tooltip (throughput), "
                  f"{sum(lat) / len(lat) * 1000:6.0f} ms per read", flush=True)
    best = min(rows)
    print(f"BEST: intra_op_num_threads={best[1]}, workers={best[2]}: {best[0]:.0f} ms per tooltip")

if __name__ == "__main__":
    main()
