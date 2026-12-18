"""Track B: a 3-beat arp over track A's 4/4, played the way a person plays it (timing spread, more
passes, a tempo drifting against A, an off-beat start). How often does B become a clean loop:
exactly the notes played, each on its own 3-beat grid? Not a pass/fail test: a measurement for
docs/app1/topics/vamp.md, "Track B over a running beat" (2026-12-18).

    python3 app1/proto/vamp/sim_arp.py SEEDS             the short takes (TWICE x2/x4, ONCE)
    python3 app1/proto/vamp/sim_arp.py SEEDS long        long takes, drift, off-beat starts
    python3 app1/proto/vamp/sim_arp.py SEEDS x dump      what B stores for a few failing takes
"""
import random, sys
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
import test_meters as tm
from test_meters import FOUR, Q, lib, test_c, track

ARPS = {
    "3 quarters C E G": [(0, 60), (1, 64), (2, 67)],
    "6 eighths C E G C' G E": [(0, 60), (.5, 64), (1, 67), (1.5, 72), (2, 67), (2.5, 64)],
    "6 eighths C E G E G C'": [(0, 60), (.5, 64), (1, 67), (1.5, 64), (2, 67), (2.5, 72)],
    "12 sixteenths": [(i / 4, p) for i, p in enumerate([60, 64, 67, 72, 76, 72, 67, 64, 60, 64, 67, 64])],
}


def session(b_notes, reps, mode, seed, jitter, offset=0.0):
    rng, sent = random.Random(seed), []
    t = 0.0
    v = test_c.CVamp(lambda on, p: sent.append((t, p)) if on else None, once=0)
    ev = [(1 + (b + k * 4) * Q + rng.gauss(0, .01), p) for k in range(2) for b, p in FOUR]
    start = 1 + 12 * Q + offset
    ev += [(start + (b + 3 * k) * Q + rng.gauss(0, jitter), p) for k in range(reps) for b, p in b_notes]
    todo = sorted([(x, 1, p) for x, p in ev] + [(x + .08, 0, p) for x, p in ev], key=lambda e: e[0])
    switched = False
    end = start + 3 * reps * Q + 8
    for ms in range(int(1000 * end)):
        t = ms / 1000
        if not switched and t >= 1 + 10 * Q:
            lib.host_track(1)
            lib.host_set(mode, 0, 50)
            switched = True
        while todo and todo[0][0] <= t:
            _, on, p = todo.pop(0)
            v.note(t, on, p)
        v.tick(t)
    return v, sent, start + 3 * reps * Q


def judge(b_notes, sent, stop):
    """The take is clean when B holds exactly the notes played (3 beats, or 6 with each twice) and every
    pitch recurs on its own 3-beat grid at the spacing it was played with (a constant phase is fine)."""
    nb, bb, lb, tb = track(1)
    na, ba, la, ta = track(0)
    q = la / ba
    pitches = {p for _, p in b_notes}
    after = [(x, p) for x, p in sent if x > stop + .5 and p in pitches]
    if not after or bb not in (3, 6) or nb != len(b_notes) * bb // 3:
        return nb, bb, False, len(after)
    first = {}
    for b, p in b_notes:
        first.setdefault(p, b)
    x0, p0 = after[0]
    phase = (x0 - tb) / q - first[p0]                   # where the riff's beat 0 lands
    ok = all(min(abs(((x - tb) / q - phase - b + 1.5) % 3 - 1.5) for b, r in b_notes if r == p) < .2 for x, p in after)
    return nb, bb, ok, len(after)


def judge_old(b_notes, sent, stop):
    nb, bb, lb, tb = track(1)
    na, ba, la, ta = track(0)
    q = la / ba
    after = [(x, p) for x, p in sent if x > stop + .5 and p in {p for _, p in b_notes}]
    def fits(x, beats):
        return any(abs(((x - tb) / q - b + .3) % 3 - .3) < .25 for b in beats)
    ok_grid = all(fits(x, [b for b, r in b_notes if r == p]) for x, p in after)
    return nb, bb, ok_grid and bb in (3, 6) and len(after) > 0, len(after)


seeds = int(sys.argv[1]) if len(sys.argv) > 1 else 10
for name, arp in (ARPS.items() if len(sys.argv) < 3 else []):
    for mode, reps in ((0, 2), (0, 4), (1, 1)):
        for jitter in (.01, .025):
            res = [judge(arp, *session(arp, reps, mode, s, jitter)[1:]) for s in range(seeds)]
            good = sum(r[2] for r in res)
            beats = sorted({r[1] for r in res})
            print(f"{name:26} {'TWICE' if mode == 0 else 'ONCE ':5} x{reps} jitter {int(jitter*1000):2} ms: "
                  f"{good}/{seeds} clean, beats seen {beats}, e.g. {res[0]}")


def session2(b_notes, reps, mode, seed, jitter, drift, offset):
    """As session, but the player's beat is Q * drift and the take starts `offset` beats late."""
    rng, sent = random.Random(seed), []
    t = 0.0
    v = test_c.CVamp(lambda on, p: sent.append((t, p)) if on else None, once=0)
    ev = [(1 + (b + k * 4) * Q + rng.gauss(0, .01), p) for k in range(2) for b, p in FOUR]
    start = 1 + (12 + offset) * Q
    qb = Q * drift
    ev += [(start + (b + 3 * k) * qb + rng.gauss(0, jitter), p) for k in range(reps) for b, p in b_notes]
    todo = sorted([(x, 1, p) for x, p in ev] + [(x + .08, 0, p) for x, p in ev], key=lambda e: e[0])
    switched = False
    stop = start + 3 * reps * qb
    for ms in range(int(1000 * (stop + 8))):
        t = ms / 1000
        if not switched and t >= 1 + 10 * Q:
            lib.host_track(1)
            lib.host_set(mode, 0, 50)
            switched = True
        while todo and todo[0][0] <= t:
            _, on, p = todo.pop(0)
            v.note(t, on, p)
        v.tick(t)
    return sent, stop


if __name__ == "__main__" and len(sys.argv) == 3:
    print("---- long takes, drift, offset")
    for name in ("3 quarters C E G", "6 eighths C E G C' G E", "12 sixteenths"):
        arp = ARPS[name]
        for reps, jitter, drift, offset in ((6, .03, 1.0, 0), (6, .03, 1.02, 0), (6, .03, 0.98, 0),
                                            (6, .03, 1.0, .5), (6, .03, 1.0, 1), (3, .03, 1.0, 2)):
            res = [judge(arp, *session2(arp, reps, 0, s, jitter, drift, offset)) for s in range(seeds)]
            good = sum(r[2] for r in res)
            print(f"{name:24} x{reps} jit {int(jitter*1000)} drift {drift} start +{offset} beats: "
                  f"{good}/{seeds} clean, beats {sorted({r[1] for r in res})}, notes {sorted({r[0] for r in res})}")


def dump(name, reps, drift, offset, seed, jitter=.03):
    arp = ARPS[name]
    sent, stop = session2(arp, reps, 0, seed, jitter, drift, offset)
    nb, bb, lb, tb = track(1)
    q = lb / bb
    notes = sorted((lib.host_get(1000 + i) / test_c.TK / q, lib.host_get(3000 + i) / test_c.TK / q, lib.host_get(2000 + i) & 0x7F)
                   for i in range(nb))
    print(f"{name} seed {seed}: {nb} notes, {bb} beats; played {[(b, p - 0x30 if p > 0x30 else p) for b, p in arp]}")
    print("   stored (pos beats, raw beats, note byte):", [(round(a, 2), round(r, 2), n) for a, r, n in notes])


if __name__ == "__main__" and len(sys.argv) > 3:
    for seed in range(3):
        dump("12 sixteenths", 6, 1.0, 0, seed)
    for seed in range(3):
        dump("3 quarters C E G", 6, 1.0, 0, seed)
