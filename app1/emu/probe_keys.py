"""For every panel key: where does it go, and where does EXIT bring you back? On the top screen and
in Vamp. Each key runs in a fresh emulated unit; several run at once.

    python probe_keys.py IMAGE [OUT.json] [--keys K1,K2] [--workers N]

Prints one line per key and start:  START  KEY  -> page P (lit pixels)  EXIT -> page Q (lit)
"""
import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor

from emu import KEYS, Unit

VAMP_PAGE = 93


def open_vamp(u):
    u.combo("B/G", "C/H", after=3)
    return u.page() == VAMP_PAGE


def probe(image, start, key):
    with Unit(image) as u:
        u.boot(120)
        if start == "vamp" and not open_vamp(u):
            return {"error": "Vamp didn't open (page %d)" % u.page()}
        u.press(key, after=1.5)
        p1, l1 = u.page(), u.lit()
        u.press("EXIT", after=1.5)
        p2, l2 = u.page(), u.lit()
        return {"page": p1, "lit": l1, "exit_page": p2, "exit_lit": l2}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("image")
    ap.add_argument("out", nargs="?")
    ap.add_argument("--keys", default="")
    ap.add_argument("--starts", default="top,vamp")
    ap.add_argument("--workers", type=int, default=16)
    a = ap.parse_args()
    keys = [k for k in a.keys.split(",") if k] or sorted(k for k in KEYS if k != "EXIT")
    jobs = [(s, k) for s in a.starts.split(",") for k in keys]
    results = {}
    with ThreadPoolExecutor(a.workers) as ex:
        futs = {ex.submit(probe, a.image, s, k): (s, k) for s, k in jobs}
        for f in futs:
            s, k = futs[f]
            try:
                r = f.result()
            except Exception as e:          # report, go on with the others
                r = {"error": str(e)}
            results["%s %s" % (s, k)] = r
            if "error" in r:
                print("%-4s %-16s ERROR %s" % (s, k, r["error"]), flush=True)
            else:
                print("%-4s %-16s -> page %3d (%4d lit)  EXIT -> page %3d (%4d lit)"
                      % (s, k, r["page"], r["lit"], r["exit_page"], r["exit_lit"]), flush=True)
    if a.out:
        json.dump(results, open(a.out, "w"), indent=1, sort_keys=True)


if __name__ == "__main__":
    sys.exit(main())
