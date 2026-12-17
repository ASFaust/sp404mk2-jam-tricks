#!/usr/bin/env python3
"""Undo on the SP's C code (app1/payload/vamp_undo.c): scripted performances as in test_engine.py,
with "undo" and "del" pressed in the middle of a pass, then the loop that must remain.

    python3 app1/proto/vamp/test_undo.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_c  # noqa: E402  (compiles the C code)
import test_engine  # noqa: E402
from test_engine import A, S, check  # noqa: E402

test_engine.engine.Vamp = test_c.CVamp
X = [(0.5 * S, 60), (3.5 * S, 62)]     # between the riff's steps: added, never replacing
Y = [(1.5 * S, 64), (4.5 * S, 65)]


def main():
    bad = 0
    bad += check("undo a take: the riff alone again", [(0, A), (1, A), (2, X), (3, "undo")], {0: A}, 4)
    bad += check("two takes, one undo: the first stays",
                 [(0, A), (1, A), (2, X), (3, Y), (4, "undo")], {0: sorted(A + X)}, 5)
    bad += check("two takes, two undos", [(0, A), (1, A), (2, X), (3, Y), (4, "undo"), (5, "undo")], {0: A}, 6)
    bad += check("undo a take after x2", [(0, A), (1, A), (2, "x2"), (3, Y), (4, "undo")], {0: A, 1: A}, 5)
    bad += check("undo x2 too", [(0, A), (1, A), (2, "x2"), (3, Y), (4, "undo"), (5, "undo")], {0: A}, 6)
    bad += check("DEL, then undo: the loop is back, in time",
                 [(0, A), (1, A), (2, X), (3, "del"), (4, "undo")], {0: sorted(A + X)}, 5)
    bad += check("undo the take-over: nothing plays", [(0, A), (1, A), (2, "undo")], {0: []}, 3)
    bad += check("SINGLE: undo brings the replaced note back",
                 [(0, A), (1, A), (2, [(2 * S, 60)]), (3, "undo")], {0: A}, 4)
    bad += check("SINGLE, no undo: replaced (control)",
                 [(0, A), (1, A), (2, [(2 * S, 60)])], {0: sorted(A[:2] + [(2 * S, 60)] + A[3:])}, 3)
    bad += check("more undos than edits: the loop stays empty",
                 [(0, A), (1, A), (2, "undo"), (3, "undo"), (4, "undo")], {0: []}, 5)

    lib = test_c.lib
    lib.host_init(test_c.CB(lambda *a: None))
    for n, k, want in ((448, 10, 4), (6, 200, 200), (100, 40, None)):
        got = lib.host_stress(n, k)
        ok = got > 0 and (want is None or got == want)
        print(f"{'journal: %d notes saved %d times' % (n, k):52} {'ok' if ok else 'FAILED'} ({got} kept)")
        bad += not ok
    return bad


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
