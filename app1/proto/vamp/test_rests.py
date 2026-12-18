#!/usr/bin/env python3
"""RESTS, the third record mode, on the SP's C code (app1/payload/vamp_engine.c, vamp_find.c): ONCE without
the silent bar. SUB PAD plays a rest: heard for the timing, never played. The riff ends at the first bar
line that passes with nothing on it, and the loop starts on that bar line.

    python3 app1/proto/vamp/test_rests.py
"""
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_c  # noqa: E402  (compiles the C code)

SEEDS = 20
Q = 0.5                                                 # a beat at 120 BPM
R = None                                                # a rest


def play(notes, mode=2, seed=0, until=12.0):
    """notes: [(beat, pitch or R)] from t = 1 s. Returns the engine and [(time, pitch)] it played."""
    rng, sent = random.Random(seed), []
    t = 0.0
    v = test_c.CVamp(lambda on, p: sent.append((t, p)) if on else None, once=mode)
    todo = sorted((1 + b * Q + rng.gauss(0, .012), p) for b, p in notes)
    todo = sorted([(x, True, p) for x, p in todo] + [(x + .1, False, p) for x, p in todo if p is not R],
                  key=lambda e: e[0])
    for ms in range(int(until * 1000)):
        t = ms / 1000
        while todo and todo[0][0] <= t:
            _, on, p = todo.pop(0)
            if p is R:
                v.rest(t)
            else:
                v.note(t, on, p)
        v.tick(t)
    return v, sent


def check(name, notes, beats, mode=2):
    """The loop: `beats` long, starting right after them on the riff's bar line, with the riff's notes only."""
    failed, why = 0, ""
    start = 1 + beats * Q
    tune = [(b * Q, p) for b, p in notes if p is not R]
    for seed in range(SEEDS):
        v, sent = play(notes, mode, seed, until=start + 3 * beats * Q + 1)
        want = [(start + k * beats * Q + x, p) for k in range(2) for x, p in tune]     # as check_once
        got = sent[:len(want)]
        first = got[0][0] if got else 0
        ok = v.cells and abs(v.length - beats * Q) < .06 and -.03 < first - want[0][0] < .2 and len(got) == len(want) \
            and all(p == r and abs(x - y) < (.2 if i == 0 else .25) for i, ((x, p), (y, r)) in enumerate(zip(got, want)))
        if not ok and not why:
            why = f" seed {seed}: length {v.length if v.cells else 0:.2f}, first {first:.2f}, due {start:.2f}, {len(got)} of {len(want)}"
        failed += not ok
    print(f"{name:52} {'ok' if failed <= 1 else 'FAILED'} ({failed} of {SEEDS} wrong{why})")
    return failed > 1


def main():
    bad = 0
    bad += check("4/4: a rest on beat 4, no silent bar", [(0, 48), (1, 51), (2, 53), (3, R)], 4)
    bad += check("3/4: a rest on beat 3", [(0, 48), (1, 51), (2, R)], 3)
    bad += check("2 bars: bar 2 opens with a rest", [(0, 48), (1, 51), (2, 53), (3, 55), (4, R), (5, 51), (6, 53), (7, R)], 8)
    bad += check("2 bars: a note on the bar line goes on", [(0, 48), (1, 51), (2, 53), (3, 55), (4, 48), (5, 51), (6, 53), (7, R)], 8)
    bad += check("rests at the start count too", [(0, R), (1, 48), (2, 51), (3, 53)], 4)
    # controls: ONCE waits a silent bar; SUB PAD rests are ignored outside RESTS
    v, sent = play([(0, 48), (1, 51), (2, 53), (3, R)], mode=1)
    once_first = sent[0][0] if sent else 0
    ok = once_first > 1 + 4 * Q + .5                    # ONCE hears no rest: 3/4, then a silent bar
    print(f"{'control: ONCE starts later (no rests, silent bar)':52} {'ok' if ok else 'FAILED'} (first note {once_first:.2f})")
    bad += not ok
    v, sent = play([(0, 48), (1, 51), (2, 53), (3, 55), (5, 51), (6, 53), (7, R)], until=8)
    ok = v.cells and abs(v.length - 4 * Q) < .06
    print(f"{'control: no rest on the bar line: the riff ends there':52} {'ok' if ok else 'FAILED'} "
          f"(length {v.length if v.cells else 0:.2f})")
    bad += not ok
    v, sent = play([(0, R), (1, R), (2, R), (3, R)], mode=1)
    ok = not v.cells and not sent
    print(f"{'control: rests alone in ONCE: nothing':52} {'ok' if ok else 'FAILED'}")
    bad += not ok
    return bad


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
