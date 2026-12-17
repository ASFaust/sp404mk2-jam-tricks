#!/usr/bin/env python3
"""Tracks on the SP's C code: SHIFT + BANK selects one (an empty one is a one-part loop on the grid of the
first), they play together, mute, DEL clears one, SHIFT + DEL all; undo brings them back.

    python3 app1/proto/vamp/test_tracks.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_c  # noqa: E402  (compiles the C code)
import test_engine  # noqa: E402
from test_engine import A, S, check  # noqa: E402

test_engine.engine.Vamp = test_c.CVamp
X = [(0.5 * S, 60), (3.5 * S, 62)]
Y = [(1.5 * S, 64), (4.5 * S, 65)]
AX = sorted(A + X)
TWO = [(0, A), (1, A), (2, ("track", 1)), (3, X)]      # A on track A, X on track B


def main():
    bad = 0
    bad += check("track B plays with track A", TWO, {0: AX}, 4)
    bad += check("mute A: only B", TWO + [(4, ("mute", 1))], {0: X}, 5)
    bad += check("mute and unmute", TWO + [(4, ("mute", 1)), (5, ("mute", 0))], {0: AX}, 6)
    bad += check("DEL on B: A alone", TWO + [(4, "del")], {0: A}, 5)
    bad += check("DEL on B, undo: both", TWO + [(4, "del"), (5, "undo")], {0: AX}, 6)
    bad += check("DEL on A: B goes on in time", TWO + [(4, ("track", 0)), (5, "del")], {0: X}, 6)
    bad += check("SHIFT + DEL: nothing", TWO + [(4, ("clear_all",))], {0: []}, 5)
    bad += check("SHIFT + DEL, one undo: both back", TWO + [(4, ("clear_all",)), (5, "undo")], {0: AX}, 6)
    bad += check("undo a take on B: A alone", TWO + [(4, "undo")], {0: A}, 5)
    bad += check("x2 on B only: B is two parts", TWO + [(4, "x2"), (5, Y)],
                 {0: AX, 1: sorted(A + X + Y)}, 6)
    bad += check("back to A: what is played goes to A", TWO + [(4, ("track", 0)), (5, Y)],
                 {0: sorted(A + X + Y)}, 6)
    return bad


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
