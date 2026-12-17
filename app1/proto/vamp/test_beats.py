#!/usr/bin/env python3
"""Beats on ordinary pads: how soon does the recognizer find the loop, and is its length right?

    python3 app1/proto/vamp/test_beats.py
Each beat is played 6 times, tight, loose, and loose with mistakes (missed and extra hits).
"""
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import detect  # noqa: E402

PAD = 1000                  # pitches from here on are ordinary pads
BEATS = {                   # 16ths; K kick, S snare, H hat, B kick + hat, X snare + hat
    "kick, snare": "K...S...",
    "kick, snare, 2 kicks": "K...S...K.K.S...",
    "boom bap": "K...S..K..K.S...",
    "boom bap with hats": "B.H.X.HKH.B.X.H.",
    "rock with hats": "B.H.X.H.B.B.X.H.",
    "house with off hats": "K.H.X.H.K.H.X.H.",
    "one pad, straight": "K...K...K...K...",
    "one pad, 8ths": "K.K.K.K.",
    "one pad, rhythm": "K..K..K.....K...",
    "one pad, rhythm 2": "K.....K.K.......",
}
HITS = {"K": [0], "S": [1], "H": [2], "B": [0, 2], "X": [1, 2]}


def perform(beat, bpm, rng, jitter, mistakes, passes=6):
    s, t, notes = 15 / bpm, 1.0, []
    for _ in range(passes):
        for i, c in enumerate(beat):
            for pad in HITS.get(c, []):
                if rng.random() >= mistakes:
                    notes.append((t + i * s + rng.gauss(0, jitter), PAD + pad))
            if c == "." and rng.random() < mistakes / 2:
                notes.append((t + i * s + rng.gauss(0, jitter), PAD + rng.randrange(3)))
        t += len(beat) * s * (1 + rng.gauss(0, jitter / 3))
    return sorted(notes)


def main():
    for name, beat in BEATS.items():
        line = f"{name:22}"
        for jitter, mistakes in ((.012, 0), (.025, 0), (.025, .04)):
            right, never, after, lengths, total = 0, 0, [], {}, 0
            for bpm in (75, 90, 105, 120, 140):
                for seed in range(20):
                    total += 1
                    loop = detect.take_over(perform(beat, bpm, random.Random(seed), jitter, mistakes))
                    if not loop:
                        never += 1
                        continue
                    k = loop.length / (15 / bpm * len(beat))
                    half = len(beat) // 2
                    plain = set(beat) <= set("K.") and beat[:half] == beat[half:]
                    right += abs(k - round(k)) < .04 and round(k) >= 1 or beat[:half] == beat[half:] and abs(
                        2 * k - round(2 * k)) < .06 or plain and k < 1.6
                    after.append((loop.at - 1) / (15 / bpm * len(beat)))
            after.sort()
            mid, late = (after[len(after) // 2], after[len(after) * 9 // 10]) if after else (0, 0)
            line += f" | right {100 * right // total:3}% never {100 * never // total:3}% after {mid:.1f} ({late:.1f})"
        print(line)


if __name__ == "__main__":
    print(f"{'':22} | tight, 12 ms{'':26} | loose, 25 ms{'':26} | loose, 4% mistakes")
    main()
