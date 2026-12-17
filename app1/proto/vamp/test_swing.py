#!/usr/bin/env python3
"""SWING on the SP's C code (app1/payload/vamp_engine.c, vamp_snap): a riff in 8ths, looped with QUANT
100 %, then swung. Every second 8th must come later by (swing - 50) % of two 8ths, the others stay.

    python3 app1/proto/vamp/test_swing.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_c  # noqa: E402  (compiles the C code)
import test_engine  # noqa: E402

lib = test_c.lib
E = 0.25                                # an 8th at 120 BPM
RIFF = [(i * E, q) for i, q in enumerate((48, 55, 51, 55, 53, 55, 51, 55))]     # one bar of 8ths


class Swung(test_c.CVamp):
    swing = 50

    def __init__(self, send, **kw):
        super().__init__(send, **kw)
        lib.host_set(0, 0, 100)
        lib.host_swing(self.swing)


def main():
    test_engine.L = 8 * E
    test_engine.engine.Vamp = Swung
    bad = 0
    for swing in (50, 58, 66, 75):
        Swung.swing = swing
        worst, parts = 0.0, set()
        for seed in range(10):
            v, sent, _ = test_engine.run([(0, RIFF), (1, RIFF)], passes=8, jitter=0.01, seed=seed)
            parts.add((lib.host_get(3), lib.host_get(12)))
            for k, p, q in sent:
                if k < 3:
                    continue
                i = int(p / E + 0.25)       # swung notes come up to half an 8th late
                want = i * E + ((swing - 50) / 100 * 2 * E if i % 2 else 0)
                worst = max(worst, abs(p - want))
        ok = worst < 0.006 and len(parts) == 1
        print(f"{'swing %d %%: 8ths' % swing:52} {'ok' if ok else 'FAILED'} "
              f"(worst {worst * 1000:.1f} ms; beats, parts {sorted(parts)})")
        bad += not ok
    return bad


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
