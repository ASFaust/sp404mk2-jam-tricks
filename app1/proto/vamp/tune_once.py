#!/usr/bin/env python3
"""Score ONCE on single passes of the test riffs; with --tune, search for better weights."""
import argparse
import collections
import dataclasses
import multiprocessing
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import once  # noqa: E402
import riffs  # noqa: E402


def cases(seed, n):
    rng = random.Random(seed)
    rec = list(riffs.recorded())
    for c in rec:
        for a, b in riffs.PASSES[c.name]:
            yield "recorded", c.name, [(t, q) for t, q in c.notes if a - .02 <= t < b - .02], b - a, c.beats
    for i in range(n):
        for kind in ("varied", "synthetic", "synthetic"):
            base = rng.choice(rec)
            c = riffs.varied(rng, base, riffs.PASSES[base.name]) if kind == "varied" else riffs.synthetic(rng)
            notes, _, end = riffs.perform(rng, c.loop, c.length, 1, rng.uniform(0, 1.5))
            if len(notes) >= 4:
                yield kind, c.name, notes, c.length, c.beats


def judge(args):
    (kind, name, notes, length, beats), p = args
    out = []
    for meter in (0, 4 if beats % 4 == 0 and beats != 12 and beats != 24 else 3):
        g = once.guess(notes, meter, p)
        r = g.length / length if g else 0
        out.append("right" if abs(r - 1) < .05 else "none" if not g else "half" if abs(r - .5) < .03 else
                   "double" if abs(r - 2) < .1 else "wrong")
    return kind, name, out, g and g.length, length


def score(pool, data, p):
    return pool.map(judge, [(c, p) for c in data], chunksize=16)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-n", type=int, default=150)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--tune", type=int, default=0, help="number of random steps")
    a = ap.parse_args()
    with multiprocessing.Pool() as pool:
        p = once.OnceParams()
        data = list(cases(a.seed, a.n))
        rng = random.Random(5)
        goal = lambda rs: sum((w == "right") * (2 if k == "synthetic" else 4) * (1, 1.5)[i]
                              for k, _, o, *_ in rs for i, w in enumerate(o))
        best = goal(score(pool, data, p)) if a.tune else 0
        for _ in range(a.tune):
            q = dataclasses.replace(p)
            for f in rng.sample([f.name for f in dataclasses.fields(p)], 2):
                setattr(q, f, getattr(q, f) * rng.lognormvariate(0, 0.3))
            s = goal(score(pool, data, q))
            if s > best:
                best, p = s, q
        if a.tune:
            print({k: round(v, 3) for k, v in dataclasses.asdict(p).items()})
            data = list(cases(a.seed + 1000, a.n))          # fresh riffs
        rs = score(pool, data, p)
    for kind in ("recorded", "varied", "synthetic"):
        for i, label in enumerate(("no hint", "hint")):
            c = collections.Counter(r[2][i] for r in rs if r[0] == kind)
            n = sum(c.values())
            print(f"{kind:10} {label:8} {n:4} " + "  ".join(f"{k} {100 * c[k] / n:.0f}%" for k in
                                                           ("right", "half", "double", "wrong", "none")))
    for r in rs:
        if r[0] == "recorded":
            print("  ", r[1][:40], r[2], f"got {r[3]:.2f}, true {r[4]:.2f}" if r[3] else "")


if __name__ == "__main__":
    main()
