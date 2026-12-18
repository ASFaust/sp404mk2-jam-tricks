#!/usr/bin/env python3
"""GRID and per-track settings on the SP's C code (vamp_engine.c vamp_snap, settings, select_track).

- With QUANT 100 % every note of the loop lies on the chosen grid (Roland's QTIZE RESO values).
- SWING, GRID and QUANT belong to the selected track: swinging track B leaves track A straight, and
  selecting A again brings A's settings back to the knobs.

    python3 app1/proto/vamp/test_grid.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_c  # noqa: E402  (compiles the C code)
import test_engine  # noqa: E402

lib = test_c.lib
E = 0.25                                # an 8th at 120 BPM
RIFF = [(i * E, q) for i, q in enumerate((48, 55, 51, 55, 53, 55, 51, 55))]     # one bar of 8ths
B = [(0.5 * E, 60), (3.5 * E, 62), (5.5 * E, 64)]                               # off-8ths, track B
NAMES = ["AUTO", "4", "4.3", "8", "8.3", "16", "16.3", "32"]
STEP = {1: 2 * E, 2: 4 * E / 3, 3: E, 4: 2 * E / 3, 5: E / 2, 6: E / 3, 7: E / 4}   # one step, s


class Exact(test_c.CVamp):
    def __init__(self, send, **kw):
        super().__init__(send, **kw)
        lib.host_set(0, 0, 100)


def on_grid(sent, step, start=3, pitches=None):
    worst = 0.0
    for k, p, q in sent:
        if k >= start and (pitches is None or q in pitches):
            worst = max(worst, abs(p - round(p / step) * step))
    return worst


def main():
    test_engine.L = 8 * E
    test_engine.engine.Vamp = Exact
    bad = 0
    for g, step in STEP.items():
        worst = 0.0
        for seed in range(10):
            _, sent, _ = test_engine.run([(0, RIFF), (1, RIFF), (2, ("grid", g))], passes=7, jitter=0.02, seed=seed)
            worst = max(worst, on_grid(sent, step))
        ok = worst < 0.002
        print(f"{'grid ' + NAMES[g] + ': every note on it':52} {'ok' if ok else 'FAILED'} (worst {worst * 1000:.1f} ms)")
        bad += not ok

    # per track: swing B, A stays straight; back on A the knobs show A's settings
    script = [(0, RIFF), (1, RIFF), (2, ("track", 1)), (3, B), (4, ("swing", 75)), (5, ("grid", 5))]
    worst_a, moved_b, knobs = 0.0, 0, set()
    for seed in range(10):
        _, sent, _ = test_engine.run(script, passes=8, jitter=0.01, seed=seed)
        worst_a = max(worst_a, on_grid(sent, E, start=6, pitches={48, 51, 53, 55}))
        moved_b += all(abs(p - round(p / (E / 2)) * (E / 2)) > 0.03 for k, p, q in sent if k >= 6 and q in (60, 62, 64))
        test_engine.run(script + [(6, ("track", 0))], passes=8, seed=seed)
        knobs.add((lib.host_get(15), lib.host_get(13), lib.host_get(14)))
    ok = worst_a < 0.002 and moved_b == 10
    print(f"{'swing on B: A stays on straight 8ths, B swings':52} {'ok' if ok else 'FAILED'} "
          f"(A worst {worst_a * 1000:.1f} ms, B swung in {moved_b} of 10)")
    bad += not ok
    ok = knobs == {(0, 50, 0)}
    print(f"{'back on A: the knobs show A (swing off, grid AUTO)':52} {'ok' if ok else 'FAILED'} {sorted(knobs)}")
    bad += not ok
    return bad


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
