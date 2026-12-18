#!/usr/bin/env python3
"""Tracks on the SP's C code: SHIFT + BANK selects one (an empty one is a one-part loop on the grid of the
first), they play together, mute, DEL + BANK clears one, DEL + SHIFT all, DEL + pad deletes that pad's
notes from the selected track; undo brings them back. START/END: the listener forgets what it heard.

    python3 app1/proto/vamp/test_tracks.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_c  # noqa: E402  (compiles the C code)
import test_engine  # noqa: E402
from test_engine import A, S, check  # noqa: E402

test_engine.engine.Vamp = test_c.CVamp
X = [(0.5 * S, 60), (2.5 * S, 62), (3.5 * S, 63), (5.5 * S, 67)]     # apart from Y: SINGLE would replace
Y = [(1.5 * S, 64), (4.5 * S, 65)]
AX = sorted(A + X)
TWO = [(0, A), (1, A), (2, ("track", 1)), (3, X), (4, X)]      # A on track A, X twice on track B


def main():
    bad = 0
    bad += check("track B plays with track A", TWO, {0: AX}, 6)     # 5: waits for a player once, as the first loop
    bad += check("mute A: only B", TWO + [(5, ("mute", 1))], {0: X}, 6)
    bad += check("mute and unmute", TWO + [(5, ("mute", 1)), (6, ("mute", 0))], {0: AX}, 7)
    bad += check("DEL on B: A alone", TWO + [(5, "del")], {0: A}, 6)
    bad += check("DEL on B, undo: both", TWO + [(5, "del"), (6, "undo")], {0: AX}, 7)
    bad += check("DEL on A: B goes on in time", TWO + [(5, ("track", 0)), (6, "del")], {0: X}, 7)
    bad += check("SHIFT + DEL: nothing", TWO + [(5, ("clear_all",))], {0: []}, 6)
    bad += check("SHIFT + DEL, one undo: both back", TWO + [(5, ("clear_all",)), (6, "undo")], {0: AX}, 7)
    bad += check("undo a take on B: A alone", TWO + [(5, "undo")], {0: A}, 6)
    bad += check("x2 on B only: B is two parts", TWO + [(5, "x2"), (6, Y)],
                 {0: AX, 1: sorted(A + X + Y)}, 7)
    bad += check("back to A: what is played goes to A", TWO + [(5, ("track", 0)), (6, Y)],
                 {0: sorted(A + X + Y)}, 7)
    bad += check("DEL + BANK A while on B: B alone", TWO + [(5, ("clear_track", 0))], {0: X}, 6)
    bad += check("DEL + BANK A, undo: both", TWO + [(5, ("clear_track", 0)), (6, "undo")], {0: AX}, 7)
    bad += check("DEL + BANK C (empty): both stay", TWO + [(5, ("clear_track", 2))], {0: AX}, 6)
    bad += check("DEL + pad 60 on B", TWO + [(5, ("delete", 60))], {0: sorted(A + X[1:])}, 6)
    bad += check("DEL + pad 51 on B: A keeps its 51s", TWO + [(5, ("delete", 51))], {0: AX}, 6)
    bad += check("DEL + pad 51 on A", TWO + [(5, ("track", 0)), (6, ("delete", 51))],
                 {0: sorted([n for n in A if n[1] != 51] + X)}, 7)
    bad += check("DEL + pad, undo", TWO + [(5, ("delete", 60)), (6, "undo")], {0: AX}, 7)
    bad += check("START/END mid-riff: no loop from it", [(0, A), (1, A), (1, ("forget",))], {0: []}, 2)
    bad += check("START/END, then the riff twice: loops", [(0, A), (1, ("forget",)), (2, A), (3, A)],
                 {0: A}, 4)
    return bad


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
