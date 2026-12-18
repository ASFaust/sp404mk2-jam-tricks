#!/usr/bin/env python3
"""A new track over a running loop (item 6 of round 2) on the SP's C code: it is recognized with the record
modes of the first loop (TWICE, ONCE, ONCE + RESTS), keeps the running tempo, gets its own length and meter
(a 3/4 track over a 4/4 one) and starts on a beat of the running loop.

    python3 app1/proto/vamp/test_meters.py
"""
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_c  # noqa: E402  (compiles the C code)

lib = test_c.lib
SEEDS = 20
Q = 0.5                                                 # a beat at 120 BPM
R = None                                                # a rest (SUB PAD in RESTS)
FOUR = [(0, 48), (1, 51), (1.5, 53), (2, 55), (3, 51)]  # track A: 4/4, beats
THREE = [(0, 36), (0.5, 38), (1, 41), (1.5, 43), (2, 40)]   # track B: 3/4, ends on its last beat


def session(b_notes, mode, seed, offset=0.0, until=None):
    """A: FOUR twice (TWICE), then track B in `mode` playing b_notes from beat 12 (+ offset s).
    Returns the engine and [(time, pitch, track)] of what it played."""
    rng, sent = random.Random(seed), []
    t = 0.0
    v = test_c.CVamp(lambda on, p: sent.append((t, p)) if on else None, once=0)
    ev = [(1 + (b + k * 4) * Q + rng.gauss(0, .01), p) for k in range(2) for b, p in FOUR]
    start = 1 + 12 * Q + offset
    ev += [(start + b * Q + rng.gauss(0, .01), p) for b, p in b_notes]
    todo = sorted([(x, 1, p) for x, p in ev] + [(x + .1, 0, p) for x, p in ev if p is not R], key=lambda e: e[0])
    switched = False
    for ms in range(int(1000 * (until or start + 14))):
        t = ms / 1000
        if not switched and t >= 1 + 10 * Q:
            lib.host_track(1)
            lib.host_set(mode, 0, 50)
            switched = True
        while todo and todo[0][0] <= t:
            _, on, p = todo.pop(0)
            if p is R:
                v.rest(t)
            else:
                v.note(t, on, p)
        v.tick(t)
    return v, sent


def track(k):
    lib.host_track(k)
    lib.vamp_tick_engine(lib.host_get(2))        # select it (the engine does that in its tick)
    return lib.host_get(5), lib.host_get(3), lib.host_get(1) / test_c.TK, lib.host_get(2) / test_c.TK


def check(name, b_notes, mode, twice=False, beats=3, offset=0.0):
    failed, why = 0, ""
    notes = b_notes + [(b + 3, p) for b, p in b_notes] if twice else b_notes
    for seed in range(SEEDS):
        v, sent = session(notes, mode, seed, offset)
        nb, bb, lb, tb = track(1)
        na, ba, la, ta = track(0)
        q = la / ba                         # the beat as the loop keeps it
        on_beat = abs((tb - ta) / q - round((tb - ta) / q)) < .01
        # the last 4 s: B's pitches come every 3 beats on its own grid, A's every 4
        late = [(x, p) for x, p in sent if x > sent[-1][0] - 4]
        def fits(x, t0, n, beats):          # x lies on one of the beats of a loop of n beats from t0
            return any(abs(((x - t0) / q - b + .3) % n - .3) < .3 for b in beats)
        b_ok = all(fits(x, tb, beats, [b for b, q in b_notes if q == p]) for x, p in late if p in dict(map(reversed, b_notes)))
        a_ok = all(fits(x, ta, 4, [b for b, q in FOUR if q == p]) for x, p in late if p in dict(map(reversed, FOUR)))
        heard_b = any(p == b_notes[0][1] for x, p in late if p is not R)
        ok = nb and bb == beats and abs(lb - beats * q) < .002 and na == 5 and ba == 4 and on_beat and b_ok and a_ok and heard_b
        if not ok and not why:
            why = f" seed {seed}: B {nb} notes {bb} beats {lb:.3f} s, A {na}/{ba}, on beat {on_beat}, B ok {b_ok}, A ok {a_ok}"
        failed += not ok
    print(f"{name:52} {'ok' if failed <= 1 else 'FAILED'} ({failed} of {SEEDS} wrong{why})")
    return failed > 1


def fresh_after_clear(seed):
    """FOUR on track A at 120 BPM, DEL + BANK A (no other track has notes), then FOUR at 90 BPM twice:
    Vamp starts over, so the new riff sets its own tempo instead of keeping the old one."""
    rng, sent = random.Random(seed), []
    t = 0.0
    v = test_c.CVamp(lambda on, p: sent.append((t, p)) if on else None, once=0)
    q2 = 60 / 90
    ev = [(1 + (b + k * 4) * Q + rng.gauss(0, .01), p) for k in range(2) for b, p in FOUR]
    start = 9
    ev += [(start + (b + k * 4) * q2 + rng.gauss(0, .01), p) for k in range(2) for b, p in FOUR]
    todo = sorted([(x, 1, p) for x, p in ev] + [(x + .1, 0, p) for x, p in ev], key=lambda e: e[0])
    cleared = None
    for ms in range(int(1000 * (start + 8 * q2 + 3))):
        t = ms / 1000
        if cleared is None and t >= 7:
            v.clear_track(t, 0)
            v.tick(t)
            cleared = (lib.host_get(16), lib.host_get(17), lib.host_get(15))
        while todo and todo[0][0] <= t:
            _, on, p = todo.pop(0)
            v.note(t, on, p)
        v.tick(t)
    return cleared, lib.host_get(17), lib.host_get(5), lib.host_get(1) / test_c.TK


def main():
    bad = 0
    bad += check("TWICE: B in 3/4 over A in 4/4", THREE, 0, twice=True)
    wrong, why = 0, ""
    for seed in range(20):
        cleared, looping, n, length = fresh_after_clear(seed)
        ok = cleared == (0, 0, 0) and looping and n == 5 and abs(length - 4 * 60 / 90) < .02
        if not ok and not why:
            why = f" seed {seed}: after DEL (beat, looping, track) {cleared}, then looping {looping}, {n} notes, {length:.3f} s"
        wrong += not ok
    print(f"{'DEL + BANK on the only track: a new start, new tempo':52} {'ok' if not wrong else 'FAILED'} ({wrong} of 20 wrong{why})")
    bad += wrong > 0
    bad += check("TWICE, all 80 ms late: B on A's beats", THREE, 0, twice=True, offset=.08)
    bad += check("ONCE: B in 3/4", THREE, 1)
    bad += check("ONCE + RESTS: B in 3/4, a rest on beat 3", [(0, 36), (0.5, 38), (1, 41), (2, R)], 2)
    four_b = [(0, 36), (1, 38), (1.5, 41), (2, 43), (3, 40)]
    v, sent = session(four_b + [(b + 4, p) for b, p in four_b], 0, 0)
    nb, bb, lb, tb = track(1)
    ok = nb == 5 and bb == 4
    print(f"{'control, TWICE: B in 4/4 is 4 beats':52} {'ok' if ok else 'FAILED'} ({nb} notes, {bb} beats)")
    bad += not ok
    lib.host_undo()
    v.tick(30.0)
    nb, _, _, _ = track(1)
    na, _, _, _ = track(0)
    ok = nb == 0 and na == 5
    name = "undo the take-over on B: B listens again, A stays"
    print(f"{name:52} {'ok' if ok else 'FAILED'} (B {nb}, A {na} notes)")
    bad += not ok
    return bad


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
