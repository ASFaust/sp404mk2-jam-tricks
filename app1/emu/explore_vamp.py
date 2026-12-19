"""Explore Vamp's UI breadth-first in the emulator: the measured state machine.

A state is (page, screen) once pop-ups are gone. From every state found, every action is tried:
each panel key (VALUE press too), SHIFT + each key, the wheel one detent either way. A unit boots,
replays the shortest path to the state, then tries actions; while an action leaves the state as it
was, the same unit goes on with the next one, so most actions cost no boot of their own.

Checked in every state (vamp-pages.md, Vamp as a mode):
  - Vamp on (page.c's ACTIVE set) and the page is the top screen: an escape.
  - The screen blank once pop-ups are gone.

    SP404_QEMU=... SP404_EMMC=... python explore_vamp.py IMAGE OUT.json [--depth 3] [--workers 96]
          [--loop]   (a riff played first, so Vamp starts with a loop; its moving parts are masked)

OUT.json: the states (page, an ASCII picture, the path to it), the edges, the problems found.
"""
import argparse
import hashlib
import json
import sys
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor

from emu import KEYS, Unit
from test_vamp_pages import riff, vamp

ACTIVE = 0x83FEF104
TOP = 1
SETTLE = 4.5                    # a pop-up is 2 s, the BUS FX display 3.5 s
KEYS_ALL = sorted(k for k in KEYS if k != "SHIFT")
ACTIONS = KEYS_ALL + ["SHIFT+" + k for k in KEYS_ALL] + ["wheel -1", "wheel +1"]


def do(u, action):
    if action.startswith("wheel"):
        u.turn(int(action.split()[1]), after=0.1)
    elif action.startswith("SHIFT+"):
        u.combo("SHIFT", action[6:], after=0.1)
    else:
        u.press(action, after=0.1)
    u.wait(SETTLE)


def state(u, loop):
    page = u.page()
    rows = u.screen()
    if loop:                    # the loop's position bar and BPM digits move: leave them out
        rows = [r if not (50 <= y <= 56) else "" for y, r in enumerate(rows)]
    h = hashlib.sha1(("%d\n" % page + "\n".join(rows)).encode()).hexdigest()[:12]
    return h, page, u.screen(), u.u32(ACTIVE)


def problems(page, rows, active):
    out = []
    if active and page == TOP:
        out.append("the top screen while Vamp is on")
    if not any("#" in r for r in rows):
        out.append("blank screen (page %d)" % page)
    return out


class Explorer:
    def __init__(self, image, loop, depth):
        self.image, self.loop, self.depth = image, loop, depth
        self.lock = threading.Lock()
        self.states = {}        # hash -> {page, picture, path, active, problems}
        self.edges = {}         # "hash action" -> hash
        self.errors = []

    def start(self, u):
        vamp(u)
        if self.loop:
            riff(u, ["1", "2", "3", "2", "5", "2", "3", "2"])
        u.wait(SETTLE)

    def add(self, h, page, rows, active, path):
        with self.lock:
            if h in self.states:
                return False
            self.states[h] = {"page": page, "path": path, "active": bool(active),
                              "picture": [r[::2] for r in rows[::2]],
                              "problems": problems(page, rows, active)}
            return True

    def job(self, path, actions):
        """Boot, follow PATH, try ACTIONS from there. Returns (new states with their paths, the
        actions left untried)."""
        found = []
        with Unit(self.image) as u:
            self.start(u)
            for a in path:
                do(u, a)
            here = state(u, self.loop)[0]
            for i, a in enumerate(actions):
                do(u, a)
                h, page, rows, active = state(u, self.loop)
                if problems(page, rows, active):    # the moment a pop-up closes is blank: look again
                    u.wait(1.5)
                    h, page, rows, active = state(u, self.loop)
                with self.lock:
                    self.edges[here + " " + a] = h
                if self.add(h, page, rows, active, path + [a]):
                    found.append(h)
                if h != here:
                    return found, actions[i + 1:]
        return found, []

    def run(self, workers):
        with Unit(self.image) as u:
            self.start(u)
            h, page, rows, active = state(u, self.loop)
        self.add(h, page, rows, active, [])
        frontier = [h]
        with ThreadPoolExecutor(workers) as ex:
            for d in range(self.depth):
                todo = [(self.states[s]["path"], list(ACTIONS)) for s in frontier]
                frontier = []
                while todo:
                    futs = [ex.submit(self.safe_job, p, a) for p, a in todo]
                    todo = []
                    for fut in futs:
                        r = fut.result()
                        if r is None:
                            continue
                        path, found, left = r
                        frontier += found
                        if left:
                            todo.append((path, left))
                print("depth %d: %d states, %d edges, %d new" % (d + 1, len(self.states), len(self.edges),
                                                                 len(frontier)), flush=True)
                frontier = [s for s in frontier if self.states[s]["page"] != TOP or self.states[s]["active"]]

    def safe_job(self, path, actions):
        try:
            found, left = self.job(path, actions)
            return path, found, left
        except Exception:
            with self.lock:
                self.errors.append({"path": path, "actions": actions[:3], "error": traceback.format_exc(limit=3)})
            return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("image")
    ap.add_argument("out")
    ap.add_argument("--depth", type=int, default=2)
    ap.add_argument("--workers", type=int, default=96)
    ap.add_argument("--loop", action="store_true")
    a = ap.parse_args()
    t = time.time()
    x = Explorer(a.image, a.loop, a.depth)
    x.run(a.workers)
    bad = {h: s for h, s in x.states.items() if s["problems"]}
    json.dump({"states": x.states, "edges": x.edges, "errors": x.errors}, open(a.out, "w"), indent=1)
    print("%d states, %d edges, %d with problems, %d errors, %.0f s" % (
        len(x.states), len(x.edges), len(bad), len(x.errors), time.time() - t))
    for h, s in bad.items():
        print("  %s page %d: %s\n    path: %s" % (h, s["page"], "; ".join(s["problems"]), " > ".join(s["path"])))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
