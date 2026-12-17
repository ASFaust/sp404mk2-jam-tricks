"""Vamp's recognizer: find the loop in a stream of notes (docs/app1/topics/vamp.md).

Plain loops over small arrays on purpose: this is meant to become C on the SP.
A note is (time in s, pitch). `Recognizer.hear()` takes notes one at a time, as they are
played, and only ever looks back.
"""

from dataclasses import dataclass


PAD = 1000                      # pitches from here on are ordinary pads, not chromatic notes


@dataclass
class Params:
    clean: float = 0.95         # share of notes that must repeat to take over after one repeat
    grow_clean: float = 0.985   # the same, to replace a playing loop by a longer one
    loose: float = 0.80         # the same, once the loop was repeated `loose_passes` times
    loose_passes: float = 2.5
    tol: float = 0.11           # s, a repeated note may be this far off the expected time
    follow: float = 0.5         # how fast the expected time follows the player's tempo
    min_len: float = 0.9        # s, shortest loop
    max_len: float = 20.0       # s, longest loop
    min_window: float = 1.0     # s, at least this much must have been repeated
    min_notes: int = 4          # and at least this many notes
    same_notes: int = 16        # one note (or chord) repeated: this often before it's a loop
    same_hits: int = 8          # the same for ordinary pads (pitches from PAD on), steady hits
    same_rhythm: int = 5        # and for hits with a rhythm: their gaps differ by `uneven`
    uneven: float = 1.4
    chord: float = 0.05         # s, notes closer than this start together
    better: float = 0.08        # a longer loop must match this much better than a shorter one
    history: int = 128          # notes remembered


@dataclass
class Loop:
    length: float               # s
    score: float                # 0..1
    start: float                # time of beat 1 (a guess: the first note of the repeated part)
    beats: int
    notes: list                 # [(position in s, pitch)], the last full pass
    at: float                   # when it was recognized
    one: float = 0.0            # time of the latest beat 1

    @property
    def bpm(self):
        return 60 * self.beats / self.length


def compare(notes, n, i, p, passes=1.0):
    """Assume note n repeats note i. Walk back from n through `passes` loop lengths and look for
    each note one length earlier. Returns (share of notes that match, length)."""
    lag = notes[n][0] - notes[i][0]
    now, first_lag = notes[n][0], lag
    window = max(passes * lag, p.min_window)
    used, matched, total, lag_sum = set(), 0, 0, 0.0
    k = n
    while k >= 0 and (now - notes[k][0] < window - p.chord or total < p.min_notes):
        t, pitch = notes[k]
        best, best_err = -1, p.tol
        j = k - 1
        while j >= 0 and notes[j][0] >= t - lag - p.tol:
            err = abs(t - lag - notes[j][0])
            if notes[j][1] == pitch and err < best_err and j not in used:
                best, best_err = j, err
            j -= 1
        total += 1
        if best >= 0:
            used.add(best)
            matched += 1
            lag_sum += t - notes[best][0]
            lag += p.follow * (t - notes[best][0] - lag)
        k -= 1
    if matched < p.min_notes - 1:
        return 0.0, first_lag
    # notes of the earlier pass that weren't repeated
    lo = (notes[k + 1][0] if k + 1 < len(notes) else now) - lag - p.chord
    hi = now - first_lag + p.chord
    earlier = sum(1 for t, _ in notes[:n] if lo <= t <= hi)
    return 2 * matched / (total + max(earlier, matched)), lag_sum / matched


@dataclass
class BeatParams:
    """Weights of count_beats, tuned by tune_beats.py."""
    sigma: float = 0.047         # s, normal timing error
    centre: float = 91.622       # BPM
    tempo: float = 1.527          # cost of tempos away from the centre
    half: float = 0.789           # cost of needing 1/8 notes, 1/16 notes, triplets
    quarter: float = 2.326
    triplet: float = 1.981
    threes: float = 0.306         # cost of 3, 6, 12, 24 beats against 4, 8, 16
    odd: float = 2.251            # cost of 5, 7, 10, ...
    evidence: float = 0.153       # how much more a riff with many notes weighs


BEATS = (2, 3, 4, 5, 6, 7, 8, 10, 12, 16, 20, 24, 28, 32, 48, 64)


def count_beats(length, positions, p=BeatParams()):
    """How many beats fit: the notes should lie on a simple grid at a likely tempo."""
    best, best_cost = 4, 1e9
    weight = len(positions) ** p.evidence
    for beats in BEATS:
        bpm = 60 * beats / length
        if not 55 <= bpm <= 200:
            continue
        beat = length / beats
        fit = 1e9
        for parts, extra in ((1, 0.0), (2, p.half), (4, p.quarter), (3, p.triplet)):
            step = beat / parts
            # the grid may start a little before or after the first note
            for k in range(-3, 4):
                shift = k * 0.012
                err = 0.0
                for pos in positions:
                    x = (pos + shift) / step
                    e = (x - int(x + 0.5 if x >= 0 else x - 0.5)) * step / p.sigma
                    err += min(e * e, 6.0)
                fit = min(fit, weight * err / len(positions) + extra)
        tempo = bpm / p.centre if bpm > p.centre else p.centre / bpm
        odd = 0.0 if beats in (4, 8, 16, 32, 64) else p.threes if beats in (3, 6, 12, 24, 48) \
            else p.threes * 0.5 if beats == 2 else p.odd
        cost = fit + p.tempo * (tempo - 1) + odd
        if cost < best_cost:
            best, best_cost = beats, cost
    return best


class Recognizer:
    def __init__(self, params=None):
        self.p = params or Params()
        self.notes = []

    def hear(self, t, pitch):
        self.notes.append((t, pitch))
        if len(self.notes) > self.p.history:
            self.notes.pop(0)

    def find(self):
        """The loop in what was played so far, or None. Call once a chord is complete."""
        p, notes = self.p, self.notes
        found = []
        n = len(notes) - 1
        for i in range(n - 1, -1, -1):
            lag = notes[n][0] - notes[i][0]
            if lag > p.max_len:
                break
            if lag < p.min_len or notes[i][1] != notes[n][1]:
                continue
            score, length = compare(notes, n, i, p)
            if score < p.clean:         # a mistake or a changed ending: wait for more passes
                one_pass = score
                score, length = compare(notes, n, i, p, p.loose_passes)
                if score < p.loose or self.alternates(n, lag, one_pass):
                    continue
            if self.monotone(length):
                continue
            found.append((length, score))
        if not found:
            return None
        length, score = found[0]        # shortest first
        for l, s in found[1:]:
            if s >= score + p.better:
                length, score = l, s
        return self.make_loop(length, score)

    def grow(self, loop):
        """After take over: a longer loop that explains what was played since better than the
        current one (A A A A B B B B, when A is looping), or None."""
        p, notes = self.p, self.notes
        n = len(notes) - 1
        short, err = -1, 2 * p.tol
        for i in range(n):
            d = abs(notes[n][0] - notes[i][0] - loop.length)
            if notes[i][1] == notes[n][1] and d < err:
                short, err = i, d
        for i in range(n - 1, -1, -1):
            lag = notes[n][0] - notes[i][0]
            if lag > p.max_len:
                break
            if lag < 1.5 * loop.length or notes[i][1] != notes[n][1]:
                continue
            score, length = compare(notes, n, i, p)
            if score < p.grow_clean or self.monotone(length):
                continue
            if short < 0 or compare(notes, n, short, p, length / loop.length)[0] < score - 0.02:
                return self.make_loop(length, score)
        return None

    def monotone(self, length):
        """Is the last pass just one note or chord, not yet repeated very often? A bassline on one
        root says nothing about where its loop begins."""
        p, notes = self.p, self.notes
        k = len(notes) - 1
        end = notes[k][0]
        chord = {q for t, q in notes[-6:] if end - t < p.chord}
        hits, last, short, long = 1, end, 1e9, 0.0
        while k >= 0 and notes[k][1] in chord:
            gap = last - notes[k][0]
            if gap >= p.chord:
                hits, last = hits + 1, notes[k][0]
                short, long = min(short, gap), max(long, gap)
            k -= 1
        need = p.same_notes
        if min(chord) >= PAD:           # a drum pad: here the rhythm is the riff
            need = p.same_rhythm if long > p.uneven * short else p.same_hits
        return hits < need and end - last > length - p.tol

    def alternates(self, n, lag, score):
        """Is the last pass more like the one before the previous one? Then the difference is a
        changed ending (A A' A A') rather than a mistake, and the loop is twice as long."""
        p, notes = self.p, self.notes
        best, err = -1, 2 * p.tol
        for i in range(n):
            if notes[i][1] == notes[n][1] and abs(notes[n][0] - notes[i][0] - 2 * lag) < err:
                best, err = i, abs(notes[n][0] - notes[i][0] - 2 * lag)
        return best >= 0 and compare(notes, n, best, p, 0.5)[0] > score + 0.03

    def make_loop(self, length, score):
        p, notes = self.p, self.notes
        now = notes[-1][0]
        # Beat 1: the earliest note from which everything repeats one length later.
        start, tol, lag = now - length, 1.5 * p.tol, length
        k = len(notes) - 1
        misses = 0
        while k >= 0 and misses < 2:
            t, pitch = notes[k]
            hits = [u - t for u, q in notes[k + 1:] if q == pitch and abs(u - t - lag) < tol]
            if hits:
                lag += p.follow * (min(hits, key=lambda x: abs(x - lag)) - lag)
                start, misses = t, 0
            elif t < now - length:
                misses += 1
            k -= 1
        # Follow beat 1 to the last pass, so that tempo changes don't move it.
        one, k = start, 0
        while k < len(notes):
            best, err = -1, 2 * p.tol
            while k < len(notes) and notes[k][0] < one + length + 2 * p.tol:
                d = abs(notes[k][0] - one - length)
                if d < err and any(q == notes[k][1] for t, q in notes if abs(t - one) < p.chord):
                    best, err = k, d
                k += 1
            if best < 0:
                break
            one = notes[best][0]
        last = [(t, q) for t, q in notes if t > now - length + p.chord]
        pos = sorted(((t - one) % length, q) for t, q in last)
        pos = [(x - length if x > length - p.chord else x, q) for x, q in pos]
        beats = count_beats(length, [x for x, _ in pos])
        return Loop(length, score, start, beats, sorted(pos), now + p.chord, one)


def take_over(notes, params=None):
    """Play the notes to a Recognizer; return the first loop it finds (or None)."""
    r = Recognizer(params)
    for k, (t, pitch) in enumerate(notes):
        r.hear(t, pitch)
        if k + 1 < len(notes) and notes[k + 1][0] - t < r.p.chord:
            continue                    # the chord isn't complete yet
        loop = r.find()
        if loop:
            return loop
    return None
