#!/usr/bin/env python3
"""Random search for the weights of detect.count_beats, on seeds evaluate.py doesn't use."""
import dataclasses
import multiprocessing
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import detect  # noqa: E402
import evaluate  # noqa: E402
import riffs  # noqa: E402

RANGES = dict(sigma=(.015, .06), centre=(90, 130), tempo=(.5, 8), half=(0, 1.5), quarter=(0, 4),
              triplet=(0, 5), threes=(0, 3), odd=(.5, 8), evidence=(0, 1))


def loops(seed):
    out = []
    for c in riffs.cases(seed, 100):
        r = evaluate.judge((c, detect.Params()))
        if r["result"] == "right":
            out.append((c.beats, r["loop"].length, [x for x, _ in r["loop"].notes]))
    return out


DATA = []


def score(p):
    good = 0.0
    for beats, length, pos in DATA:
        ratio = detect.count_beats(length, pos, p) / beats
        good += 1.0 if ratio == 1 else 0.3 if ratio in (2, .5) else 0.0
    return good / len(DATA), p


def main():
    rng = random.Random(0)
    with multiprocessing.Pool() as pool:
        DATA.extend(x for part in pool.map(loops, range(1000, 1012)) for x in part)
    print(len(DATA), "loops; now", round(score(detect.BeatParams())[0], 3))
    best = [score(detect.BeatParams())]
    with multiprocessing.Pool() as pool:            # forks after DATA is filled
        for rnd in range(6):
            tries = []
            for _ in range(400):
                base = dataclasses.asdict(rng.choice(best)[1])
                for k, (lo, hi) in RANGES.items():
                    if rnd == 0:
                        base[k] = rng.uniform(lo, hi)
                    elif rng.random() < .4:
                        base[k] = min(hi, max(lo, base[k] + rng.gauss(0, (hi - lo) * .15)))
                tries.append(detect.BeatParams(**base))
            best = sorted(best + pool.map(score, tries, chunksize=10), key=lambda x: -x[0])[:10]
            print(rnd, round(best[0][0], 3), flush=True)
    print({k: round(v, 3) for k, v in dataclasses.asdict(best[0][1]).items()})


if __name__ == "__main__":
    main()
