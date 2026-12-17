#!/usr/bin/env python3
"""Score the recognizer on all test riffs.

    python3 app1/proto/vamp/evaluate.py [-n 100] [--seed 1] [--set threshold=0.85 ...] [-v]

What take over did:
  right     the whole loop, length within 4 %
  part      a shorter stretch that really does repeat in the riff (the known A A A B limit)
  wrong     anything else, including a loop found in the noodling
  none      nothing found
passes = how much of the riff had been played at take over, in passes (only for "right").
bpm / notes / beat 1 are counted among the "right" ones: tempo correct (x2 and /2 listed apart),
loop notes at the right pitch and place (F1), beat 1 within 0.12 s.
"""

import argparse
import collections
import multiprocessing
import os
import statistics
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import detect  # noqa: E402
import riffs  # noqa: E402


def repeats_itself(case, length):
    """Does the clean riff contain two identical stretches of this length, back to back?"""
    clean = sorted((pos + k * case.length, q) for k in range(3) for pos, q in case.loop)
    for t0, _ in clean:
        if t0 >= case.length:
            break
        a = [(t - t0, q) for t, q in clean if t0 - .01 <= t < t0 + length * .97]
        b = [(t - t0 - length, q) for t, q in clean if t0 + length * .97 <= t < t0 + 2 * length * .97]
        if len(a) > 2 and len(a) == len(b) and all(
                any(q == r and abs(x - y) < .06 + .03 * length for y, r in b) for x, q in a):
            return True
    return False


def note_f1(case, loop):
    """Compare loop contents at the best rotation; also return that rotation."""
    best, shift = 0.0, 0.0
    scale = case.length / loop.length
    got = [(x * scale, q) for x, q in loop.notes]
    for x0, q0 in got:
        for y0, r0 in case.loop:
            if q0 != r0:
                continue
            d, used = y0 - x0, set()
            for x, q in got:
                for j, (y, r) in enumerate(case.loop):
                    e = (x + d - y + case.length / 2) % case.length - case.length / 2
                    if q == r and j not in used and abs(e) < 0.12:
                        used.add(j)
                        break
            f = 2 * len(used) / (len(got) + len(case.loop))
            if f > best:
                best, shift = f, d
    return best, (shift + case.length / 2) % case.length - case.length / 2


def judge(args):
    case, params = args
    loop = detect.take_over(case.notes, params)
    r = {"kind": case.kind, "name": case.name, "result": "none", "loop": loop, "true": case.length}
    if loop is None:
        return r
    if not case.loop:
        r["result"] = "wrong"
        return r
    played = (loop.at - case.starts[0]) / case.length
    if loop.at > case.end + 0.5:
        r["result"] = "late"
    elif abs(loop.length / case.length - 1) < 0.04 + 0.04 * (case.kind == "recorded"):
        ratio = loop.beats / case.beats
        f1, shift = note_f1(case, loop)
        r.update(result="right", passes=played, f1=f1, beat1=abs(shift) < 0.12,
                 bpm="ok" if ratio == 1 else "x2" if ratio == 2 else "/2" if ratio == .5 else "off")
    elif loop.length < case.length and repeats_itself(case, loop.length):
        r["result"] = "part"
    else:
        r["result"] = "wrong"
    return r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-n", type=int, default=100)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--set", nargs="*", default=[])
    ap.add_argument("-v", action="store_true", help="list the cases that went wrong")
    a = ap.parse_args()
    params = detect.Params()
    for s in a.set:
        k, v = s.split("=")
        setattr(params, k, type(getattr(params, k))(float(v)))
    with multiprocessing.Pool() as pool:
        results = pool.map(judge, [(c, params) for c in riffs.cases(a.seed, a.n)], chunksize=8)
    by = collections.defaultdict(list)
    for r in results:
        by[r["kind"]].append(r)
    print(f"{'':10} {'n':>4} {'right':>6} {'part':>5} {'wrong':>6} {'late':>5} {'none':>5}  "
          f"{'passes':>6}  {'bpm ok':>6} {'x2':>4} {'/2':>4} {'off':>4}  {'notes':>5} {'beat 1':>6}")
    for kind, rs in by.items():
        c = collections.Counter(r["result"] for r in rs)
        ok = [r for r in rs if r["result"] == "right"]
        b = collections.Counter(r["bpm"] for r in ok)
        pc = lambda x, n=len(rs): f"{100 * x / n:.0f}%" if n else "-"
        print(f"{kind:10} {len(rs):4} {pc(c['right']):>6} {pc(c['part']):>5} {pc(c['wrong']):>6} "
              f"{pc(c['late']):>5} {pc(c['none']):>5}  "
              + (f"{statistics.median(r['passes'] for r in ok):6.2f}  {pc(b['ok'], len(ok)):>6} "
                 f"{pc(b['x2'], len(ok)):>4} {pc(b['/2'], len(ok)):>4} {pc(b['off'], len(ok)):>4}  "
                 f"{statistics.mean(r['f1'] for r in ok):5.2f} {pc(sum(r['beat1'] for r in ok), len(ok)):>6}"
                 if ok else ""))
    if a.v:
        for r in results:
            if r["result"] in ("wrong", "none", "late") and r["kind"] != "random":
                l = r["loop"]
                print(f"{r['kind']:10} {r['result']:6} {r['name']:34} true {r['true']:.2f}  "
                      + (f"got {l.length:.2f} score {l.score:.2f} at {l.at:.2f}, {len(l.notes)} notes" if l else ""))


if __name__ == "__main__":
    main()
