"""Fuzz Vamp in the emulator: random keys, SHIFT/DEL combos, pads, wheel and knobs, with a loop
running. After every step, the rules of Vamp as a mode (vamp-pages.md):

  1. While Vamp is on (page.c's ACTIVE word set), the page is never the top screen.
  2. The screen is never blank for longer than a pop-up (3 s).
  3. Vamp's clock runs.
  4. Vamp ends only by EXIT on its own page (it may be reopened with BANK B + C).

    SP404_QEMU=... SP404_EMMC=... python fuzz_vamp.py IMAGE [--seeds 0-7] [--steps 150]

Each seed is one unit; a failure prints the seed and the steps so far, to replay with --seeds N.
"""
import argparse
import random
import sys
import time
import traceback
from concurrent.futures import ThreadPoolExecutor

from emu import KEYS, Unit
from test_vamp_pages import BASE, L, VAMP, riff, vamp

ACTIVE = 0x83FEF104
TOP = 1
TRACE = False
KEYS_ALL = [k for k in KEYS if k not in ("SHIFT",)]
PADS = [str(i) for i in range(1, 17)]


class Broke(Exception):
    pass


def hit(u, k):
    if k in PADS:
        u.pad(k, after=0.15)
    else:
        u.key(k, True)
        u.wait(0.15)
        u.key(k, False)
        u.wait(0.25)


def held_through(rng):
    """SHIFT and/or DEL held through several presses, let go in a random order; sometimes SHIFT
    goes before the key does (the key's release then comes without SHIFT)."""
    mods = rng.choice([["SHIFT"], ["SHIFT"], ["DEL"], ["SHIFT", "DEL"], ["DEL", "SHIFT"]])
    keys = [rng.choice(KEYS_ALL + PADS) for _ in range(rng.randint(1, 4))]
    early = rng.random() < 0.3 and keys[-1] not in PADS
    def f(u):
        for m in mods:
            u.key(m, True)
            u.wait(0.15)
        for k in keys[:-1]:
            hit(u, k)
        last = keys[-1]
        if early:                       # SHIFT/DEL up while the last key is still down
            u.key(last, True)
            u.wait(0.15)
            for m in rng.sample(mods, len(mods)):
                u.key(m, False)
                u.wait(0.1)
            u.key(last, False)
            u.wait(0.4)
            return
        hit(u, last)
        for m in rng.sample(mods, len(mods)):
            u.key(m, False)
            u.wait(0.1)
        u.wait(0.3)
    return "+".join(mods) + " held: " + " ".join(keys) + (" (let go first)" if early else ""), f


def actions(rng):
    """One random step: (description, function of the unit)."""
    if rng.random() < 0.25:
        return held_through(rng)
    r = rng.random()
    if r < 0.40:
        k = rng.choice(KEYS_ALL)
        return k, lambda u: u.press(k, after=0.4)
    if r < 0.55:
        k = rng.choice(KEYS_ALL)
        return "SHIFT+" + k, lambda u: u.combo("SHIFT", k, after=0.4)
    if r < 0.62:
        k = rng.choice(KEYS_ALL + PADS)
        if k in PADS:
            def f(u, k=k):
                u.key("DEL", True)
                u.wait(0.15)
                u.pad(k, after=0.15)
                u.key("DEL", False)
                u.wait(0.3)
            return "DEL+pad " + k, f
        return "DEL+" + k, lambda u: u.combo("DEL", k, after=0.4)
    if r < 0.85:
        p = rng.choice(PADS)
        return "pad " + p, lambda u: u.pad(p, after=0.2)
    if r < 0.90:
        p = rng.choice(PADS)
        def f(u, p=p):
            u.key("SHIFT", True)
            u.wait(0.15)
            u.pad(p, after=0.15)
            u.key("SHIFT", False)
            u.wait(0.4)
        return "SHIFT+pad " + p, f
    if r < 0.95:
        d = rng.choice([-3, -1, 1, 3])
        return "wheel %+d" % d, lambda u: u.turn(d)
    k = rng.choice(["CTRL 1", "CTRL 2", "CTRL 3"])
    v = rng.randrange(0, 4096)
    return "%s=%d" % (k, v), lambda u: u.knob(k, v)


def fuzz(image, seed, steps):
    rng = random.Random(seed)
    log = []
    with Unit(image) as u:
        try:
            run_steps(u, rng, steps, log)
        except Broke as e:
            raise Broke("%s\n    last steps: %s" % (e, ", ".join(log[-12:])))
    return log


def run_steps(u, rng, steps, log):
    if True:
        vamp(u)
        riff(u, ["1", "2", "3", "2", "5", "2", "3", "2"])
        u.wait(1.0)
        blank_since = None
        for i in range(steps):
            page0, on0 = u.page(), u.u32(ACTIVE)
            what, f = actions(rng)
            log.append(what)
            clock = u.u32(BASE + L["clock"])
            f(u)
            page, on = u.page(), u.u32(ACTIVE)
            if TRACE:
                print("  %-60s page %3d ACTIVE %08x obj %08x lit %d" % (what[:60], page, on, u.u32(ACTIVE + 4), u.lit()),
                      flush=True)
            if on and page == TOP:
                u.wait(1.0)                     # a page on its way back to Vamp
                if u.u32(ACTIVE) and u.page() == TOP:
                    raise Broke("rule 1: the top screen while Vamp is on (ACTIVE %08x, Vamp's page object %08x)"
                                % (u.u32(ACTIVE), u.u32(ACTIVE + 4)))
            exits = what.count("EXIT")          # SHIFT/DEL + EXIT is EXIT too; two EXITs: back to Vamp, out
            if on0 and not on and not (exits and page0 == VAMP or exits >= 2):
                raise Broke("rule 4: Vamp ended by %s on page %d" % (what, page0))
            if on and u.u32(BASE + L["clock"]) == clock:
                raise Broke("rule 3: Vamp's clock stopped")
            if u.lit() == 0:
                blank_since = blank_since or time.time()
                if time.time() - blank_since > 3.0:
                    u.wait(1.0)
                    if u.lit() == 0:
                        raise Broke("rule 2: the screen blank for 4 s (page %d)" % u.page())
            else:
                blank_since = None
            if not on:                          # left by EXIT: back in
                u.wait(1.0)
                u.combo("B/G", "C/H", after=3)
                log.append("(reopen Vamp)")


def run(image, seed, steps):
    t = time.time()
    try:
        fuzz(image, seed, steps)
        return seed, None, time.time() - t
    except Broke as e:
        return seed, str(e), time.time() - t
    except Exception:
        return seed, traceback.format_exc(limit=4), time.time() - t


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("image")
    ap.add_argument("--seeds", default="0-7")
    ap.add_argument("--steps", type=int, default=150)
    ap.add_argument("--trace", action="store_true")
    a = ap.parse_args()
    global TRACE
    TRACE = a.trace
    lo, _, hi = a.seeds.partition("-")
    seeds = list(range(int(lo), int(hi or lo) + 1))
    failed = 0
    with ThreadPoolExecutor(len(seeds)) as ex:
        for seed, err, secs in ex.map(lambda s: run(a.image, s, a.steps), seeds):
            print("seed %-4d %s (%.0f s)" % (seed, "ok" if not err else "FAIL: " + err, secs), flush=True)
            failed += err is not None
    print("%d FAILED" % failed if failed else "all passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
