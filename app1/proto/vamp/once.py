"""Vamp's ONCE mode: the length of a riff that was played a single time.

Nothing repeats, so the length can't be measured. But the notes show the beat, and a loop is a whole
number of bars: it ends on a bar line after the last note. `meter` (4 or 3 beats in a bar) is the
player's hint; 0 lets the notes decide.
"""

import math
from dataclasses import dataclass


@dataclass
class OnceParams:
    """Weights, tuned by tune_once.py."""
    sigma: float = 0.03        # s, normal timing error
    centre: float = 81.153       # BPM
    tempo: float = 1.276          # cost of tempos away from the centre
    half: float = 0.839           # cost of needing 1/8 notes, 1/16 notes, triplets
    quarter: float = 2.148
    triplet: float = 1.656
    threes: float = 0.226         # cost of bars of 3 when there is no hint
    bars: float = 1.788           # cost of 3, 5, 6, 7 bars against 1, 2, 4, 8
    rest: float = 0.841           # cost per beat of silence after the last note
    tight: float = 1.722          # cost of a last note much shorter than the usual one


@dataclass
class Guess:
    length: float               # s, from the first note
    beats: int
    meter: int
    cost: float


def guess(notes, meter=0, p=OnceParams(), released=0.0):
    """notes: [(time, pitch)], a riff played once. `released`: when the last key came up."""
    times = []
    for t, _ in sorted(notes):
        if not times or t - times[-1] > 0.05:
            times.append(t)
    if len(times) < 3:
        return None
    start, last = times[0], times[-1] - times[0]
    pos = [t - start for t in times]
    n = len(pos)
    gaps = sorted(b - a for a, b in zip(pos, pos[1:]))
    usual = gaps[len(gaps) // 2]
    best = None
    beat, finer = 60 / 200, 1 + min(0.01, 0.02 / last)
    while beat <= 60 / 55:
        bpm = 60 / beat
        tempo = p.tempo * abs(math.log2(bpm / p.centre))
        fit, shift = 1e9, 0.0
        for parts, extra in ((1, 0.0), (2, p.half), (4, p.quarter), (3, p.triplet)):
            step = beat / parts
            w = 2 * math.pi / step
            s = math.atan2(sum(math.sin(w * x) for x in pos), sum(math.cos(w * x) for x in pos)) / w
            err = 0.0
            for x in pos:
                e = (x - s - step * round((x - s) / step)) / p.sigma
                err += min(e * e, 6.0)
            # the first note lies on the beat, not merely somewhere on the grid
            c = err / n + extra
            if c < fit:
                fit, shift = c, s
        for m in ((meter,) if meter else (4, 3)):
            k = int((last - shift) / beat / m + 0.12 / m) + 1       # bars up to the next line
            for bars in (k, k + 1):
                length = bars * m * beat
                tail = length - last
                if released - start > length + 0.5 * beat:
                    continue
                cost = fit + tempo + (p.threes if m == 3 and not meter else 0.0)
                cost += 0.0 if bars in (1, 2, 4, 8, 16) else p.bars
                cost += p.rest * max(0.0, tail - usual) / beat
                cost += p.tight * max(0.0, 1 - tail / usual)
                if length >= 0.9 and (best is None or cost < best.cost):
                    best = Guess(length, bars * m, m, cost)
        beat *= finer
    return best
