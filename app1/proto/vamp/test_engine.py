#!/usr/bin/env python3
"""Plays scripted performances to the engine, 1 ms at a time, and checks the resulting loop."""
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import engine  # noqa: E402

S = 0.2
A = [(i * S, q) for i, q in enumerate((48, 51, 53, 55, 53, 51))]
L = 6 * S
SEEDS = 40


def run(script, passes=16, jitter=0.012, seed=0, chords=False):
    """script: [(pass number, notes or "x2")]; "x2" and "rec" are pressed in the middle of the pass. The
    player keeps time with the loop once it runs. Returns the engine and its sent notes as
    [(pass, position, pitch)], passes counted like in the script, plus all on/off messages."""
    rng, raw, now, todo, offs = random.Random(seed), [], 0.0, list(script), []
    v = engine.Vamp(lambda on, q: raw.append((now, on, q)), chords=chords)
    zero, length, ahead, running = 1.0, L, [], False
    ms = 0
    while now < zero + passes * length:
        now = ms / 1000
        ms += 1
        if v.cells and not running:
            running = True
            k = round((v.t0 - zero) / length)
            zero, length = v.t0 - k * v.length, v.length
        while todo and now >= zero + todo[0][0] * length - 0.08:
            k, what = todo.pop(0)
            start = zero + k * length
            ahead += [(start + length / 2, what)] if isinstance(what, (str, tuple)) else [
                (start + p * length / L + rng.gauss(0, jitter), q) for p, q in what]
            ahead.sort(key=lambda x: x[0])
        while ahead and ahead[0][0] <= now:
            _, q = ahead.pop(0)
            if q == "x2":
                v.double(now)
            elif q == "rec":
                v.set_recording(not v.recording)
            elif isinstance(q, tuple):      # (method of the C engine, its arguments), e.g. ("edit", op, part, dir)
                getattr(v, q[0])(now, *q[1:])
            elif q == "undo":
                v.undo(now)
            elif q == "del":
                v.clear(now)
            else:
                v.note(now, True, q)
                offs.append((now + 0.1, q))
        while offs and offs[0][0] <= now:
            v.note(now, False, offs.pop(0)[1])
        v.tick(now)
    sent = []
    for t, on, q in raw:
        if on:
            k = int((t - zero + 0.06) // length)
            sent.append((k, (t - zero - k * length) * L / length, q))
    return v, sent, raw


def check(name, script, want, quiet, **kw):
    """want: {pass number: notes the loop alone must play there}, the same in every later round;
    quiet: the first pass from which on the player does nothing."""
    bad = 0
    for seed in range(SEEDS):
        v, sent, raw = run(script, seed=seed, **kw)
        ok = 0 <= sum(1 if on else -1 for _, on, _ in raw) <= 4
        for k in range(quiet, 15):
            got = [(p, q) for c, p, q in sent if c == k]
            exp = list(want[(k - quiet) % len(want)])
            near = 0.09 if k == quiet else 0.07     # the loop waits 60 ms, once, when the player stops
            for p, q in got:
                hit = next((x for x in exp if x[1] == q and -0.07 < p - x[0] < near), None)
                ok = ok and hit is not None
                if hit:
                    exp.remove(hit)
            ok = ok and not exp
            if not ok:
                break
        if not ok and not bad:
            print("  first failure: seed", seed, "pass", k, v.names(), [(round(p, 2), q) for p, q in got])
        bad += not ok
    print(f"{name:52} {'ok' if not bad else f'{bad} of {SEEDS} FAILED'}")
    return bad


def check_once():
    """The riff once, its end pause, one bar of silence, then the loop on the bar line."""
    q = 0.5                                             # a beat at 120 BPM
    four = [(0, 48), (q, 51), (1.5 * q, 53), (2 * q, 55), (3 * q, 51)]
    rest = [(0, 48), (q / 2, 51), (q, 53), (1.5 * q, 55), (2 * q, 51)]                # beats 3 1/2, 4 empty
    three = [(i * q / 2, p) for i, p in enumerate((48, 51, 53, 55, 53, 51))]
    two = four + [(5 * q, 48), (6 * q, 51), (7 * q, 55)]    # bar 2 begins with a rest
    bad = 0
    for name, notes, meter, later, beats, bar in (
            ("4/4", four, 0, None, 4, 4), ("3/4", three, 0, None, 3, 3), ("4/4, rest at the end, hint", rest, 4, None, 4, 4),
            ("rest inside, 2 bars", two, 4, None, 8, 4), ("hint after the start", three, 0, 4, 4, 4)):
        failed, why = 0, ""
        for seed in range(SEEDS):
            rng, sent = random.Random(seed), []
            t = 0.0
            v = engine.Vamp(lambda on, p: sent.append((t, p)) if on else None, once=True, meter=meter)
            todo = sorted((1 + x + rng.gauss(0, .012), p) for x, p in notes)
            todo = sorted([(x, True, p) for x, p in todo] + [(x + .1, False, p) for x, p in todo])
            for ms in range(14000):
                t = ms / 1000
                while todo and todo[0][0] <= t:
                    v.note(t, *todo.pop(0)[1:])
                v.tick(t)
                if later and v.cells and v.meter != later:
                    v.set_meter(later)
            due = 1 + (beats + bar) * q if not later else 1 + 6 * q     # the hint came after the start
            first = sent[0][0] if sent else 0
            want = [(due + k * beats * q + x, p) for k in range(2) for x, p in notes]
            ok = v.cells and v.beats * 60 / v.length < 130 and abs(v.length - beats * q) < .1 and abs(first - due) < .15 \
                and all(p == r and abs(x - y) < .25 for (x, p), (y, r) in zip(sent, want))
            if not ok and not why:
                why = f" seed {seed}: length {v.length if v.cells else 0:.2f}, first {first:.2f}, due {due:.2f}"
            failed += not ok
        print(f"{'once: ' + name:52} {'ok' if failed <= 1 else 'FAILED'} ({failed} of {SEEDS} wrong{why})")
        bad += failed > 1
    return bad


def check_practice():
    """Recording off on an empty track: nothing is heard, however often the riff comes. On again: as new."""
    bad = 0
    for once in (False, True):
        failed = 0
        for seed in range(SEEDS):
            rng, sent = random.Random(seed), []
            v = engine.Vamp(lambda on, p: sent.append(p), once=once)
            v.tick(0.0)
            if seed % 2:                                # half of them: switched off after the first pass
                v.note(.2, True, 48), v.note(.3, False, 48), v.tick(.4)
            v.set_recording(False)
            on_at, stop = 1 + 6 * L, 1 + (7 if once else 9) * L
            todo = [(1 + k * L + x + rng.gauss(0, .012), p) for k in range(9) for x, p in A]
            todo = [(x, p) for x, p in todo if x < on_at - 5 * once - .1 or on_at - .1 < x < stop - .1]
            todo = sorted([(x, True, p) for x, p in todo] + [(x + .1, False, p) for x, p in todo])
            ok = True
            for ms in range(500, int(1000 * (stop + 4))):
                t = ms / 1000
                if abs(t - (on_at - .15)) < 1e-6:
                    ok = not v.cells and not sent and not v.recording
                    v.set_recording(True)
                while todo and todo[0][0] <= t:
                    v.note(t, *todo.pop(0)[1:])
                v.tick(t)
            k = v.length / L if v.cells else 0
            failed += not (ok and v.cells and (once or abs(k - round(k)) < .03))
        print(f"{'practice, ' + ('ONCE' if once else 'TWICE') + ': no loop until recording is on':52} "
              f"{'ok' if failed <= 1 else 'FAILED'} ({failed} of {SEEDS} wrong)")
        bad += failed > 1
    return bad


def check_names():
    """The old riff stays A, only what was changed gets a new letter."""
    AA, n, m, B = [(0, A), (1, A)], [(2.5 * S, 60)], [(4.5 * S, 63)], [(0, 46)] + A[1:]
    bad = 0
    for script, want in (
            (AA + [(4, n)], "A"),
            (AA + [(4, n), (6, "x2")], "A A"),
            (AA + [(4, "x2"), (5, n)], "A B"),
            (AA + [(4, "x2"), (6, n)], "B A"),
            (AA + [(4, "x2"), (5, n), (7, m)], "A B"),                  # B again, with more notes
            (AA + [(4, "x2"), (5, n), (8, m)], "C B"),                  # then A too: B stays B
            (AA + [(3, "x2"), (4, n), (5, "x2"), (8, m)], "A B A C"),
            (AA + [(3, "x2"), (4, B), (5, "x2"), (7, B)], "A B B B"),   # the same part again
            (AA + [(3, "x2"), (3, "x2"), (4, n), (5, m), (6, B), (7, n + m)], "E B C D")):
        got = [run(script, 12, seed=seed)[0].names() for seed in range(SEEDS)]
        failed = sum(x != want for x in got)
        print(f"{'named ' + want:52} {'ok' if not failed else f'{failed} of {SEEDS} FAILED {set(got)}'}")
        bad += failed
    return bad


def check_sloppy():
    """A loose player who keeps their own time plays one riff 3 or 5 times: nothing is added."""
    bad = 0
    for pitches in ((48, 51, 55, 60), (48, 51, 53, 55, 53, 51), (48, 51, 55, 60, 63, 60, 55, 51)):
        for passes in (3, 5):
            for jitter, allowed in ((.02, 2), (.03, 7)):        # s; allowed failures
                failed = 0
                for seed in range(SEEDS):
                    rng, t, todo = random.Random(seed), 1.0, []
                    for _ in range(passes):
                        step = max(1.04 / len(pitches), .173) * (1 + rng.gauss(0, jitter))
                        for q in pitches:
                            on = t + rng.gauss(0, jitter)
                            todo += [(on, True, q), (on + .08, False, q)]
                            t += step
                    todo.sort()
                    log = []
                    v = engine.Vamp(lambda on, q: None, log.append)
                    for ms in range(12000):
                        while todo and todo[0][0] <= ms / 1000:
                            v.note(ms / 1000, *todo.pop(0)[1:])
                        v.tick(ms / 1000)
                    failed += any(x.startswith("changed") for x in log)
                name = f"sloppy: {len(pitches)} notes, {passes} passes, {jitter * 1000:.0f} ms"
                print(f"{name:52} {'ok' if failed <= allowed else 'FAILED'} ({failed} of {SEEDS} changed)")
                bad += failed > allowed
    return bad


def main():
    AA = [(0, A), (1, A)]
    top, mid, own = (0, 72), (2.5 * S, 60), (3.5 * S, 51)
    up, low = A + [top], [top] + A[1:]
    bad = 0
    bad += check("A A, then nothing", AA, [A], 2)
    bad += check("playing along changes nothing", AA + [(k, A) for k in range(2, 7)], [A], 7)
    bad += check("one note between steps comes back next round", AA + [(4, [mid])], [A + [mid]], 5)
    bad += check("so does one with a pitch of the riff", AA + [(4, [own])], [A + [own]], 5)
    bad += check("and one right at the end of the pass", AA + [(4, [(5.5 * S, 60)])], [A + [(5.5 * S, 60)]], 5)
    bad += check("on the first step, SINGLE: replaces", AA + [(4, [top])], [low], 5)
    bad += check("on the first step, CHORD: joins", AA + [(4, [top])], [up], 5, chords=True)
    bad += check("a played chord, SINGLE: stays a chord", AA + [(4, [(0, 72), (0, 75)])],
                 [[(0, 72), (0, 75)] + A[1:]], 5)
    bad += check("x2, note in the 2nd half: A B", AA + [(4, "x2"), (5, [mid])], [A, A + [mid]], 6)
    bad += check("same, on the first step", AA + [(4, "x2"), (5, [top])], [A, low], 6)
    bad += check("x2, note in the 1st half one round later: B A", AA + [(4, "x2"), (6, [mid])], [A, A + [mid]], 7)
    bad += check("A B, x2, change the last: A B A C",
                 AA + [(3, "x2"), (4, [mid]), (5, "x2"), (8, [(4.5 * S, 63)])],
                 [A, A + [mid], A, A + [mid, (4.5 * S, 63)]], 9)
    bad += check("long melody: x2 x2, then 4 passes",
                 AA + [(3, "x2"), (3, "x2"), (4, [mid]), (5, [(.5 * S, 63)]), (6, [(4.5 * S, 65)])],
                 [A, A + [mid], A + [(.5 * S, 63)], A + [(4.5 * S, 65)]], 7)
    solo = [(k, [(.5 * S, 60), (2 * S, 63), (3.1 * S, 51), (4.5 * S, 65)]) for k in range(5, 8)]
    bad += check("recording off, solo: nothing changes", AA + [(4, "rec")] + solo, [A], 5)
    bad += check("recording on again: the note goes in", AA + [(4, "rec")] + solo + [(8, "rec"), (9, [mid])],
                 [A + [mid]], 10)
    bad += check_once()
    bad += check_practice()
    bad += check_names()
    bad += check_sloppy()
    return bad


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
