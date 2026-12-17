#!/usr/bin/env python3
"""Plays scripted performances to the engine, 1 ms at a time, and checks the resulting loop."""
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import evolve as engine  # noqa: E402

S = 0.2
A, B, C = ([(i * S, q) for i, q in enumerate(x)] for x in
           ((48, 51, 53, 55, 53, 51), (46, 51, 53, 55, 53, 51), (48, 51, 53, 58, 53, 51)))
L = 6 * S


def run(script, seconds, jitter=0.012, seed=0, chords=False):
    """script: [(pass number, notes)]. The player keeps time with the loop once it runs.
    Returns the engine, its sent notes and its log."""
    rng = random.Random(seed)
    sent, log, now, todo, offs = [], [], [0.0], list(script), []
    v = engine.Vamp(lambda on, q: sent.append((now[0], on, q)), lambda s: log.append((round(now[0], 2), s)),
                    chords=chords)
    zero, length, ahead = 1.0, L, []        # when pass 0 began, as the player feels it
    running = False
    for ms in range(int(seconds * 1000)):
        now[0] = t = ms / 1000
        if v.cells and not running:         # the loop started: follow its clock from now on
            running = True
            k = round((v.t0 - zero) / length)
            zero, length = v.t0 - k * v.length, v.length
        while todo and t >= zero + todo[0][0] * length - 0.08:
            k, notes = todo.pop(0)
            ahead += [(zero + k * length + pos * length / L + rng.gauss(0, jitter), q) for pos, q in notes]
            ahead.sort()
        while ahead and ahead[0][0] <= t:
            _, q = ahead.pop(0)
            v.note(t, True, q)
            offs.append((t + 0.1, q))
        while offs and offs[0][0] <= t:
            v.note(t, False, offs.pop(0)[1])
        v.tick(t)
    return v, sent, log


def check(name, script, want, seconds=30, even=True, chords=False):
    bad = 0
    for seed in range(40):
        v, sent, log = run(script, seconds, seed=seed, chords=chords)
        got = v.names() if v.cells else "nothing"
        ons, offs = sum(x[1] for x in sent), sum(not x[1] for x in sent)
        ok = got == want and 0 <= ons - offs <= 3
        # once the loop runs alone, every step must sound once and in time
        tail = [t for t, on, _ in sent if on and t > seconds - 4 * L]
        gaps = [b - a for a, b in zip(tail, tail[1:])]
        ok = ok and len(tail) > 20 and (not even or all(abs(g - S) < 0.06 for g in gaps))
        if not ok and not bad:
            print("  first failure, seed", seed, got, log, [round(g, 2) for g in gaps][:30])
        bad += not ok
    print(f"{name:44} {'ok' if not bad else f'{bad} of 40 FAILED'}")
    return bad


def check_melody_returns(melody):
    """The melody's first round by the loop must be complete, from its first note on."""
    failed = 0
    for seed in range(40):
        v, sent, _ = run([(0, A), (1, A)] + melody, 40, seed=seed, chords=True)
        start = v.start_of(round((1 + 10 * L - v.t0) / v.length))
        got = [q for t, on, q in sent if on and q >= 60 and start - .05 < t < start + 4 * v.length - .05]
        failed += got != [63, 65, 67, 70, 67, 60]
    print(f"{'the melody comes back complete at once':44} {'ok' if not failed else f'{failed} of 40 FAILED'}")
    return failed


def check_top_note():
    """A top note together with the first bass note, every second pass."""
    bad = 0
    for chords, want in ((True, {48, 72}), (False, {72})):
        failed = 0
        for seed in range(40):
            v, sent, _ = run([(0, A), (1, A), (8, [(0, 72)]), (10, [(0, 72)])], 30, seed=seed, chords=chords)
            firsts = [{q for q, _ in cell[0][1]} for cell in v.cells]
            # every bass note of the loop must still be sent once per pass, also while adding
            lows = sum(1 for t, on, q in sent if on and q == 48 and 1 + 8 * L - .3 < t < 1 + 12 * L - .3)
            failed += v.names() != "A B" or want not in firsts or {48} not in firsts or \
                lows != (4 if chords else 2) and not (not chords and lows <= 4)
        print(f"{'top note joins (CHORD)' if chords else 'top note replaces (SINGLE)':44} "
              f"{'ok' if not failed else f'{failed} of 40 FAILED'}")
        bad += failed
    return bad


def check_sloppy():
    """A loose player who keeps their own time plays one riff 3 or 5 times: no second pattern."""
    bad = 0
    for pitches in ((48, 51, 55, 60), (48, 51, 53, 55, 53, 51)):
        for passes in (3, 5):
            for jitter, allowed in ((.02, 2), (.03, 6)):        # s; allowed failures of 40
                failed = 0
                for seed in range(40):
                    rng, t, todo = random.Random(seed), 1.0, []
                    for _ in range(passes):
                        step = 1.04 / len(pitches) * (1 + rng.gauss(0, jitter))
                        for q in pitches:
                            on = t + rng.gauss(0, jitter)
                            todo += [(on, True, q), (on + .08, False, q)]
                            t += step
                    todo.sort()
                    v = engine.Vamp(lambda on, q: None)
                    for ms in range(12000):
                        while todo and todo[0][0] <= ms / 1000:
                            v.note(ms / 1000, *todo.pop(0)[1:])
                        v.tick(ms / 1000)
                    failed += bool(v.cells) and v.names() != "A"
                name = f"sloppy: {len(pitches)} notes, {passes} passes, {jitter * 1000:.0f} ms"
                print(f"{name:44} {'ok' if failed <= allowed else 'FAILED'} ({failed} of 40 split)")
                bad += failed > allowed
    return bad


def main():
    bad = 0
    bad += check("A A, then nothing", [(0, A), (1, A)], "A")
    bad += check("A A, two A by the loop, B x4", [(0, A), (1, A)] + [(k, B) for k in range(4, 8)], "A A A A B B B B")
    bad += check("A A A A B B B B all played", [(k, A if k < 4 else B) for k in range(8)], "A A A A B B B B")
    bad += check("A A, one A by the loop, one B", [(0, A), (1, A), (3, B)], "A A A B")
    bad += check("only the one different note, 4th pass", [(0, A), (1, A), (3, [(0, 46)])], "A A A B")
    bad += check("long wait, then B x4", [(0, A), (1, A)] + [(k, B) for k in range(12, 16)], "A A A A B B B B", 40)
    bad += check("A A A B, then the 2nd A becomes C",
                 [(0, A), (1, A), (3, B), (9, [(3 * S, 58)])], "A B A C", 40)
    bad += check("B every 2nd pass, after a few A",
                 [(0, A), (1, A), (8, B), (10, B)], "A B", 40)
    bad += check("one added note every 2nd pass, 4 times",
                 [(0, A), (1, A)] + [(k, [(2.5 * S, 60)]) for k in (8, 10, 12, 14)], "A B", 40, False)
    bad += check("B every 4th pass", [(0, A), (1, A), (9, B), (13, B)], "A A A B", 40)
    bad += check("B B every 4th pass",
                 [(0, A), (1, A)] + [(k, B) for k in (8, 9, 12, 13)], "A A B B", 40)
    melody = [(6, [(0.5 * S, 63), (3.5 * S, 65)]), (7, [(1.5 * S, 67)]),
              (8, [(0.5 * S, 70), (4.5 * S, 67)]), (9, [(2.5 * S, 60)])]
    for chords in (False, True):
        mode = "CHORD" if chords else "SINGLE"
        bad += check(f"4 passes of melody over the arp ({mode})", [(0, A), (1, A)] + melody,
                     "B C D E", 40, False, chords)
        bad += check(f"3 passes of melody ({mode})", [(0, A), (1, A)] + melody[:3],
                     "A B C D", 40, False, chords)
        bad += check(f"8 passes, the melody twice ({mode})",
                     [(0, A), (1, A)] + melody + [(k + 4, n) for k, n in melody], "B C D E", 40, False, chords)
    bad += check_melody_returns(melody)
    bad += check_top_note()
    bad += check_sloppy()
    return bad


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
