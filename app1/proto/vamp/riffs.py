"""Test riffs for the recognizer: the recorded ones, variations of them, and synthetic ones.

Every case knows the right answer: the clean loop (position in s, pitch), its length and beats,
and which part of the performance repeats it.
"""

import glob
import json
import os
import random
from dataclasses import dataclass, field

HERE = os.path.dirname(os.path.abspath(__file__))
SCALES = [(0, 2, 4, 5, 7, 9, 11), (0, 2, 3, 5, 7, 8, 10), (0, 3, 5, 7, 10), (0, 2, 4, 7, 9)]
# One clean pass (start, end in s) and the repeating part of each recording, read by eye.
PASSES = {
    "3-4th-minor-arp-A-A-A-A-B-B-B-B-": None,           # played once: no full repeat
    "3-4th-minor-arp-AAAABBBB-2x": [(0.0, 9.86), (9.86, 19.8)],
    "4-4-flute-chords-A-4x": [(0.0, 2.79), (2.78, 5.44), (5.43, 8.08), (8.08, 10.75)],
    "4-4th-difficult-one-pattern-played-twice-deceptive-subpattern-only-excludable-by-timing-2":
        [(0.0, 2.12), (2.12, 4.30), (4.30, 6.40), (6.40, 8.60), (8.60, 10.81)],
    "bassline-4-4ths-2x": [(0.0, 8.11), (8.11, 15.97)],
    "4-4-lead-2x": [(8.97, 12.76), (12.76, 16.60), (16.60, 20.66), (20.66, 24.58)],
}


@dataclass
class Case:
    name: str
    kind: str                   # recorded / varied / synthetic / mixed / random
    notes: list                 # [(time, pitch)]
    loop: list                  # the right loop, [(position, pitch)]; empty: nothing repeats
    length: float = 0.0
    beats: int = 0
    starts: list = field(default_factory=list)      # when each true pass began
    end: float = 0.0                                # when the repeating part ended


def recorded():
    for path in sorted(glob.glob(os.path.join(HERE, "riffs", "*.json"))):
        with open(path) as f:
            d = json.load(f)
        notes = [(n["t"], n["note"]) for n in d["notes"]]
        passes = PASSES.get(d["name"])
        if not passes:
            continue
        a, b = passes[0]
        yield Case(d["name"], "recorded", notes, [(t - a, q) for t, q in notes if a - .02 <= t < b - .02],
                   (passes[-1][1] - a) / len(passes), int(d["beats"]),
                   [s for s, _ in passes], passes[-1][1])


def perform(rng, loop, length, passes, feel):
    """Play a loop several times as a person would. feel 0 = machine, 1 = normal, 2 = sloppy."""
    out, starts, t0, tempo = [], [], 0.0, 1.0
    for _ in range(passes):
        starts.append(t0)
        cur = []
        last = None
        for pos, q in loop:
            if rng.random() < 0.012 * feel:
                continue                                            # missed
            if rng.random() < 0.012 * feel:
                q += rng.choice((-2, -1, 1, 2))                     # wrong key
            group = 0.0 if last is not None and abs(pos - last) < 0.005 else rng.gauss(0, 0.013 * feel)
            last = pos
            cur.append([t0 + pos * tempo + group + rng.gauss(0, 0.007 * feel), q])
            if rng.random() < 0.006 * feel:
                cur.append([cur[-1][0] + rng.uniform(0.06, 0.2), q])    # hit twice
        if len(cur) > 2 and rng.random() < 0.04 * feel:             # two notes swapped
            k = rng.randrange(len(cur) - 1)
            cur[k][1], cur[k + 1][1] = cur[k + 1][1], cur[k][1]
        out += [tuple(x) for x in cur]
        t0 += length * tempo
        tempo = min(1.08, max(0.92, tempo + rng.gauss(0, 0.012 * feel)))
    return sorted(out), starts, t0


def add_junk(rng, case, pitches):
    """Noodling before the riff, and after it."""
    front, t = [], 0.0
    for _ in range(rng.randrange(0, 9)):
        front.append((t, rng.choice(pitches)))
        t += rng.choice((0.2, 0.3, 0.45, 0.6, 0.9)) * rng.uniform(0.85, 1.15)
    case.notes = front + [(x + t, q) for x, q in case.notes]
    case.starts = [s + t for s in case.starts]
    case.end += t
    t2 = case.end
    for _ in range(rng.randrange(0, 7)):
        case.notes.append((t2, rng.choice(pitches)))
        t2 += rng.uniform(0.15, 0.7)
    case.notes.sort()
    return case


def finish(rng, name, kind, loop, length, beats, feel, junk):
    passes = rng.randrange(3, 6)
    notes, starts, end = perform(rng, loop, length, passes, feel)
    case = Case(name, kind, notes, loop, length, beats, starts, end)
    pitches = sorted({q for _, q in loop})
    return add_junk(rng, case, pitches + [pitches[0] + 2, pitches[-1] - 1]) if junk else case


def varied(rng, base, passes):
    """A recording's own pass, transposed, at another speed, played again with new errors."""
    a, b = rng.choice(passes)
    loop = sorted((max(0.0, t - a), q) for t, q in base.notes if a - 0.02 <= t < b - 0.02)
    speed = rng.uniform(0.75, 1.3)
    shift = rng.randrange(-7, 8)
    loop = [(t * speed, q + shift) for t, q in loop]
    return finish(rng, base.name, "varied", loop, (b - a) * speed, base.beats,
                  rng.uniform(0, 1.5), rng.random() < 0.5)


def synthetic(rng):
    while True:
        scale = rng.choice(SCALES)
        keys = [36 + o * 12 + s for o in range(3) for s in scale]
        beats = rng.choice((3, 4, 4, 4, 6, 8, 8, 8, 12, 16))
        bpm = rng.uniform(70, 165)
        parts = rng.choice((1, 2, 2, 2, 4, 4, 3)) if bpm < 120 else rng.choice((1, 2, 2, 2, 3))
        steps = beats * parts
        density = rng.uniform(0.35, 1.0)
        hits = [0] + [s for s in range(1, steps) if rng.random() < density]
        chords = rng.random() < 0.25
        stay = rng.choice((0.0, 0.0, 0.0, 0.5, 0.75))     # basslines stay on a note
        k = rng.randrange(5, len(keys) - 5)
        loop = []
        for s in hits:
            if rng.random() >= stay:
                k = min(len(keys) - 5, max(0, k + rng.choice((-3, -2, -1, -1, 0, 1, 1, 2, 3))))
            for q in ((keys[k], keys[k + 2], keys[k + 4]) if chords else (keys[k],)):
                loop.append((s, q))
        if beats >= 8 and rng.random() < 0.4:       # A A': second half repeats the first, end changed
            half = steps // 2
            a = [x for x in loop if x[0] < half]
            if len(a) < 4:
                continue
            loop = a + [(s + half, q) for s, q in a[:-1]] + [(a[-1][0] + half, a[-1][1] + 2)]
        if len(hits) < 4 or len({q for _, q in loop}) < 2:
            continue
        as_set = set(loop)                          # the loop must not repeat within itself
        if any(steps % d == 0 and as_set == {((s + steps // d) % steps, q) for s, q in loop}
               for d in range(2, steps + 1)):
            continue
        step = 60 / bpm / parts
        return finish(rng, f"synth {beats} beats at {bpm:.0f}, 1/{parts}", "synthetic",
                      [(s * step, q) for s, q in loop], beats * 60 / bpm, beats,
                      rng.uniform(0, 2), rng.random() < 0.5)


def mixed(rng):
    """One riff, then another: the first loop found must be the first riff."""
    a, b = synthetic(rng), synthetic(rng)
    a.notes = a.notes + [(t + a.notes[-1][0] + 0.3, q) for t, q in b.notes]
    a.kind = "mixed"
    return a


def randoms(rng):
    """Noodling that never repeats on purpose."""
    keys = [48 + o * 12 + s for o in range(2) for s in rng.choice(SCALES)]
    step, t, k, notes = rng.uniform(0.15, 0.4), 0.0, 5, []
    while t < 20:
        notes.append((t + rng.gauss(0, 0.012), keys[k]))
        k = min(len(keys) - 1, max(0, k + rng.choice((-3, -2, -1, 0, 1, 2, 3))))
        t += step * rng.choice((1, 1, 1, 2, 2, 3))
    return Case("noodling", "random", sorted(notes), [])


def cases(seed, n):
    rng = random.Random(seed)
    rec = list(recorded())
    yield from rec
    for _ in range(n):
        base = rng.choice(rec)
        yield varied(rng, base, PASSES[base.name])
        yield synthetic(rng)
        yield synthetic(rng)
        yield mixed(rng)
        yield randoms(rng)
