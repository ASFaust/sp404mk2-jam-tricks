#!/usr/bin/env python3
"""Sequence edit on the SP's C code (app1/payload/vamp_engine.c, vamp_edit): MOVE, DELETE, DUPLICATE,
REVERSE a part and LENGTH of the chain of the chain while the loop plays, then the passes that must follow. The part that is
playing when the edit comes goes on playing.

    python3 app1/proto/vamp/test_edit.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_c  # noqa: E402  (compiles the C code)
import test_engine  # noqa: E402
from test_engine import A, L, S, check  # noqa: E402

test_engine.engine.Vamp = test_c.CVamp
MOVE, DELETE, DUPLICATE, REVERSE, LENGTH = 1, 2, 3, 4, 5
Y = [(1.5 * S, 64), (4.5 * S, 65)]
Z = [(0.5 * S, 70), (2.5 * S, 72)]
AB = [(0, A), (1, A), (2, "x2"), (3, Y)]       # parts A B (B = A + Y); pass 4 plays A
B = sorted(A + Y)
C = sorted(A + Z)


def edit(op, part, direction=0):
    return ("edit", op, part, direction)


def reversed_riff(notes):
    """A's notes mirrored on the grid the C code found for it"""
    steps = test_c.lib.host_get(3) * test_c.lib.host_get(12)
    g = L / steps
    return sorted(((steps - 1 - round(p / g)) % steps * g, q) for p, q in notes)


def main():
    bad = 0
    bad += check("DELETE the other part: A alone", AB + [(4, edit(DELETE, 1))], {0: A}, 5)
    bad += check("DELETE the playing part: the next one goes on", AB + [(4, edit(DELETE, 0))], {0: B}, 5)
    bad += check("DUPLICATE B: A B B", AB + [(4, edit(DUPLICATE, 1))], {0: B, 1: B, 2: A}, 5)
    bad += check("DUPLICATE the only part: A A, then play into one",
                 [(0, A), (1, A), (2, edit(DUPLICATE, 0)), (3, Y)], {0: A, 1: B}, 4)
    # A B A B, then C over the third: A B C B; moving C left gives A C B B
    abcb = AB + [(4, "x2"), (6, Z)]
    bad += check("x2 and a new part: A B C B (control)", abcb, {0: A, 1: B, 2: C, 3: B}, 8)
    bad += check("MOVE C left: A C B B", abcb + [(8, edit(MOVE, 2, -1))], {0: C, 1: B, 2: B, 3: A}, 9)
    bad += check("MOVE C right: A B B C", abcb + [(8, edit(MOVE, 2, 1))], {0: B, 1: B, 2: C, 3: A}, 9)
    bad += check("MOVE past the end: nothing changes", abcb + [(8, edit(MOVE, 3, 1))],
                 {0: B, 1: C, 2: B, 3: A}, 9)
    bad += check("DELETE, then undo: A B again", AB + [(4, edit(DELETE, 1)), (5, "undo")], {0: A, 1: B}, 6)

    # LENGTH: shorter drops parts at the end, longer repeats the chain from its start
    bad += check("LENGTH 3 on A B: A B A", AB + [(4, edit(LENGTH, 0, 3))], {0: B, 1: A, 2: A}, 5)
    bad += check("LENGTH 5 on A B: A B A B A", AB + [(4, edit(LENGTH, 0, 5))],
                 {0: B, 1: A, 2: B, 3: A, 4: A}, 5)
    bad += check("LENGTH 1 while A plays: A alone", AB + [(4, edit(LENGTH, 0, 1))], {0: A, 1: A}, 5)
    bad += check("LENGTH 1 while B plays: A from the next pass", AB + [(5, edit(LENGTH, 0, 1))], {0: A, 1: A}, 6)
    bad += check("LENGTH 3, then undo: A B again", AB + [(4, edit(LENGTH, 0, 3)), (5, "undo")],
                 {0: A, 1: B}, 6)
    bad += check("LENGTH 3, then a new part over the copy: A B C", AB + [(4, edit(LENGTH, 0, 3)), (6, Z)],
                 {0: A, 1: B, 2: C}, 7)

    # REVERSE needs the grid the code found: run once to read it
    test_engine.run(AB, passes=5)
    rev = reversed_riff(A)
    bad += check("REVERSE A: B, then A backwards", AB + [(4, edit(REVERSE, 0))], {0: B, 1: rev}, 5)
    bad += check("REVERSE twice: A again", AB + [(4, edit(REVERSE, 0)), (5, edit(REVERSE, 0))], {0: A, 1: B}, 6)
    return bad


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
