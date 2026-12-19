#!/usr/bin/env python3
"""Sequence edit on the SP's C code (app1/payload/vamp_engine.c, vamp_edit): MOVE, DELETE, DUPLICATE,
REVERSE, LENGTH (a bar's beats) and PHASE a bar while the loop plays, then the passes that must follow. The part that is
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
MOVE, DELETE, DUPLICATE, REVERSE, LENGTH, PHASE = 1, 2, 3, 4, 5, 6
BEAT = 3 * S / 1.5                               # A: 3 beats of 0.4 s, 2 steps a beat (the C code's fit)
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


def timeline(script, bars, passes=16, seeds=test_engine.SEEDS):
    """Bars of different lengths: after the last scripted event (and one round more), the loop alone
    must play `bars` = [(length in s, notes)] round and round. Times are absolute, not cut into equal
    passes; the round's start is found from the first bar's first note. Returns the failures."""
    bad = 0
    last = max(k for k, _ in script)
    nominal = bars
    for seed in range(seeds):
        v, sent, raw = test_engine.run(script, passes=passes, seed=seed)
        f = test_c.lib.host_get(16) / 24000 / BEAT       # the tempo the loop found, against ours
        bars = [(n * f, [(p * f, q) for p, q in notes]) for n, notes in nominal]
        cycle = sum(n for n, _ in bars)
        p0, q0 = bars[0][1][0]
        ons = [(t, q) for t, on, q in raw if on]
        t_from = ons[0][0] + (last + 2) * L + cycle
        ons = [(t, q) for t, q in ons if t >= t_from]
        ok = False
        for t, q in ons:
            if t > t_from + cycle:
                break
            if q != q0:
                continue
            s0 = t - p0
            exp, k = [], 0
            while s0 + k * cycle < ons[-1][0] + 0.01:
                start = s0 + k * cycle
                for n, notes in bars:
                    exp += [(start + p, q) for p, q in notes]
                    start += n
                k += 1
            end = ons[-1][0] - 0.3          # a margin: the run stops anywhere in a round
            exp = [x for x in exp if x[0] < end]
            got = [x for x in ons if s0 - 0.07 < x[0] < end + 0.07]
            left = list(exp)
            fine = True
            for tg, qg in got:
                hit = next((x for x in left if x[1] == qg and abs(x[0] - tg) < 0.07), None)
                if hit:
                    left.remove(hit)
                elif tg < end - 0.07:       # a note the loop shouldn't play
                    fine = False
                    break
            if fine and not left:
                ok = True
                break
        if not ok and not bad:
            print("  first failure: seed", seed, v.names(), [(round(t - t_from, 2), q) for t, q in ons[:14]])
        bad += not ok
    return bad


def show(name, bad, seeds=test_engine.SEEDS):
    print(f"{name:52} {'ok' if not bad else f'{bad} of {seeds} FAILED'}")
    return bad


def within(notes, length):
    """the notes LENGTH leaves in a bar of that length (those an eighth of a beat before its end go)"""
    return [(p, q) for p, q in notes if p < length - BEAT / 8 - 0.02]


def phased(notes, length, by):
    """the notes one step (0.2 s) later per `by`, round the bar"""
    return sorted((round(p + by * S, 6) % round(length, 6), q) for p, q in notes)


def check_bars():
    """LENGTH (a bar's beats, only the selected bar) and PHASE (its notes round the bar)"""
    bad = 0
    full = [(3 * BEAT, A), (3 * BEAT, B)]
    bad += show("A B as it is (control)", timeline(AB, full))
    bad += show("LENGTH B 2 beats: its last beat goes",
                timeline(AB + [(4, edit(LENGTH, 1, 2))], [(3 * BEAT, A), (2 * BEAT, within(B, 2 * BEAT))]))
    bad += show("LENGTH B 2, then 3 again: what went comes back",
                timeline(AB + [(4, edit(LENGTH, 1, 2)), (6, edit(LENGTH, 1, 3))], full))
    bad += show("LENGTH B 5 beats: two empty beats at its end",
                timeline(AB + [(4, edit(LENGTH, 1, 5))], [(3 * BEAT, A), (5 * BEAT, B)]))
    bad += show("LENGTH A 1 beat while A plays",
                timeline(AB + [(4, edit(LENGTH, 0, 1))], [(BEAT, within(A, BEAT)), (3 * BEAT, B)]))
    bad += show("LENGTH B 2, then undo: A B again",
                timeline(AB + [(4, edit(LENGTH, 1, 2)), (6, "undo")], full))
    aa = [(0, A), (1, A), (2, "x2"), (3, A)]        # two bars, both A
    bad += show("LENGTH on the second A only: A, then a shorter A",
                timeline(aa + [(4, edit(LENGTH, 1, 2))], [(3 * BEAT, A), (2 * BEAT, within(A, 2 * BEAT))]))
    bad += show("PHASE B one step later: round the bar",
                timeline(AB + [(4, edit(PHASE, 1, 1))], [(3 * BEAT, A), (3 * BEAT, phased(B, 3 * BEAT, 1))]))
    bad += show("PHASE B later, then earlier: B again",
                timeline(AB + [(4, edit(PHASE, 1, 1)), (5, edit(PHASE, 1, -1))], full))
    bad += show("PHASE the second A: only that bar",
                timeline(aa + [(4, edit(PHASE, 1, -1))], [(3 * BEAT, A), (3 * BEAT, phased(A, 3 * BEAT, -1))]))
    for name, script, want in (
            ("letters: the second A shortened is B", aa + [(4, edit(LENGTH, 1, 2))], "A B"),
            ("letters: and back to 3 beats, A again", aa + [(4, edit(LENGTH, 1, 2)), (5, edit(LENGTH, 1, 3))], "A A"),
            ("letters: the second A phased is B", aa + [(4, edit(PHASE, 1, 1))], "A B"),
            ("letters: B shortened stays B", AB + [(4, edit(LENGTH, 1, 2))], "A B")):
        got = [test_engine.run(script, passes=8, seed=seed)[0].names() for seed in range(8)]
        bad += show(name, sum(g != want for g in got), 8)
        if any(g != want for g in got):
            print("  got", got)
    short = within(B, 2 * BEAT)
    bad += show("LENGTH B 2, then PHASE it: round the shorter bar",
                timeline(AB + [(4, edit(LENGTH, 1, 2)), (5, edit(PHASE, 1, 1))],
                         [(3 * BEAT, A), (2 * BEAT, phased(short, 2 * BEAT, 1))]))
    return bad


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

    bad += check_bars()
    # REVERSE needs the grid the code found: run once to read it
    test_engine.run(AB, passes=5)
    rev = reversed_riff(A)
    bad += check("REVERSE A: B, then A backwards", AB + [(4, edit(REVERSE, 0))], {0: B, 1: rev}, 5)
    bad += check("REVERSE twice: A again", AB + [(4, edit(REVERSE, 0)), (5, edit(REVERSE, 0))], {0: A, 1: B}, 6)
    return bad


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
