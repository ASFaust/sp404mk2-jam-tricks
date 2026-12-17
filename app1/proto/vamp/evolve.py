"""SHELVED (2026-12-17): "evolve", the loop that changes its length by itself. See vamp.md.

Not used by live.py; engine.py is the looper. Kept to become a deliberately wild mode.

Time comes from outside, so this runs live and in tests (test_evolve.py).
Rule: the pattern becomes what sounded. The loop is a list of cells, each one pass of the
riff that was recognized first. At every moment where the loop has a note or chord (a "group"):
  - the player plays something there: the loop keeps quiet, the player's notes count;
  - the player plays the loop's own note early or late: that is loose timing, not a change;
  - the player is busy but late: the loop waits `grace` before it plays;
  - otherwise the loop plays.
A melody over the running riff (B C D E, the riff still in it) is not a new section but a longer
loop: only those passes are kept.
With `chords` on, the player's notes join the loop's notes instead of replacing them; only a note
that is already in the loop is not played twice.
While the loop is a single cell A, differing passes B make it longer (A A A A B B B B); once it
has several cells, a differing pass replaces the cell it was played over. When the same new part
comes back later, the distance between the two is the new length of the loop (A B A B).
"""

import math

import detect

SIZES = (2, 4, 8, 16)           # cells in a grown loop


def grouped(notes, gap=0.05):
    """[(pos, pitch, dur)] -> [(pos, [(pitch, dur), ...])]"""
    out = []
    for pos, q, dur in sorted(notes):
        if out and pos - out[-1][0] < gap:
            out[-1][1].append((q, dur))
        else:
            out.append((pos, [(q, dur)]))
    return out


def same(a, b, tol):
    """Two cells with the same notes at about the same places?"""
    return len(a) == len(b) and all(
        abs(x[0] - y[0]) < tol and {q for q, _ in x[1]} == {q for q, _ in y[1]} for x, y in zip(a, b))


def grown_size(a, b):
    """Length in cells after b new passes followed a old ones: as played if that is 2, 4, 8
    or 16, else the largest such size below; after a long time of A, at most 8 A's count."""
    total = min(a, 8) + b
    fits = [n for n in SIZES if n <= total and n > b]
    return fits[-1] if fits else 2 * b if 2 * b in SIZES else b + 1


class Vamp:
    def __init__(self, send, log=lambda s: None, grace=0.06, quantize=0.5, params=None,
                 chords=False):
        self.send, self.log = send, log         # send(on, pitch)
        self.grace, self.quantize, self.chords = grace, quantize, chords
        self.params = params or detect.Params()
        self.clear()

    def clear(self):
        for _, q in getattr(self, "offs", []):
            self.send(False, q)
        self.rec = detect.Recognizer(self.params)
        self.played = []                        # player's notes [t, pitch, dur]
        self.check_at = None
        self.cells = []                         # the loop; empty = still listening
        self.offs = []                          # [(time, pitch)] note-offs to come
        self.last_on = {}                       # pitch -> when the loop last played it
        self.trial = None                       # how to undo the last growth
        self.handled = -1e9                     # when the last handled group was due

    # --- input ---

    def note(self, t, on, pitch):
        if not on:
            for n in reversed(self.played):
                if n[1] == pitch and n[2] is None:
                    n[2] = t - n[0]
                    break
            return
        self.played.append([t, pitch, None])
        del self.played[:-256]
        if self.cells:
            self.over_loop(t, self.played[-1])
        else:
            self.rec.hear(t, pitch)
            self.check_at = t + self.params.chord

    def tick(self, now):
        for t, q in [x for x in self.offs if x[0] <= now]:
            self.offs.remove((t, q))
            self.send(False, q)
        if not self.cells:
            if self.check_at is not None and now >= self.check_at:
                self.check_at = None
                loop = self.rec.find()
                if loop:
                    self.take_over(loop, now)
            return
        self.play(now)
        c = self.open_cell
        self.maybe_grow(c, now)
        if now > self.start_of(c + 1) + self.tol + self.grace + 0.01:
            self.close_cell(c)

    # --- the loop ---

    def snap(self, pos, finer=1):
        """Pull a position towards the grid (added notes may lie between the riff's steps)."""
        if not self.quantize:
            return pos
        step = self.length / self.beats / self.parts / finer
        return pos + self.quantize * (round(pos / step) * step - pos)

    def find_grid(self, positions):
        """Choose the coarsest grid the notes lie on; returns how far it starts after 0."""
        beat = self.length / self.beats
        for self.parts in (1, 2, 3, 4):
            step = beat / self.parts
            angles = [2 * math.pi * x / step for x in positions]
            shift = step / (2 * math.pi) * math.atan2(sum(map(math.sin, angles)), sum(map(math.cos, angles)))
            errs = [(x - shift) - step * round((x - shift) / step) for x in positions]
            if math.sqrt(sum(e * e for e in errs) / len(errs)) < min(0.035, 0.2 * step):
                return shift
        return 0.0

    def take_over(self, loop, now):
        self.length, self.beats, self.t0 = loop.length, loop.beats, loop.one
        shift = self.find_grid([x for x, _ in loop.notes])
        self.t0 += shift
        notes = []
        for pos, q in loop.notes:
            pos -= shift
            durs = [(abs((t - self.t0 - pos + self.length / 2) % self.length - self.length / 2), -t, d)
                    for t, p, d in self.played if p == q and d is not None]
            dur = min(durs)[2] if durs and min(durs)[0] < 0.2 else 0.15
            notes.append((pos, q, min(dur, 0.95 * self.length)))
        cell = [(self.snap(pos), g) for pos, g in grouped(notes)]
        gaps = [b[0] - a[0] for a, b in zip(cell, cell[1:])]
        self.tol = min(0.1, 0.30 * min([g for g in gaps if g > 0.06] or [0.3]))
        usual = sorted(gaps)[len(gaps) // 2] if gaps else 0.25    # one sloppy gap must not shrink it
        self.loose = min(0.2, 0.8 * usual)
        self.lead = 0.0                         # how late (+) or early (-) the player is lately
        self.before = {}                        # like taken, for the cell closed last
        self.cells = [cell]
        self.original = cell
        self.history = {}                       # cell no -> (what sounded, did the player change it)
        self.first = 0                          # the cell number where the loop's cell 0 was
        self.heard = max(1, round((now - loop.start) / self.length))    # passes of A so far
        self.new = []                           # passes that differed from A
        self.taken = {}                         # (cell no, group) -> the player's notes there
        self.extra = {}                         # cell no -> the player's other notes
        self.sounded = {}                       # (cell no, group) -> time the loop played it
        c = int((now - self.t0) // self.length)
        self.open_cell = c
        self.next = (c, 0)
        while self.due(self.next) < now - 0.02:
            self.sounded[self.next] = None      # played by the player before take over
            self.next = self.after(self.next)
        self.log(f"TAKE OVER  {60 * self.beats / self.length:.0f} BPM, {self.beats} beats")

    def start_of(self, c):
        return self.t0 + c * self.length

    def cell(self, c):
        return self.cells[(c - self.first) % len(self.cells)]

    def due(self, at):
        return self.start_of(at[0]) + self.cell(at[0])[at[1]][0]

    def after(self, at):
        c, g = at
        return (c, g + 1) if g + 1 < len(self.cell(c)) else (c + 1, 0)

    def play(self, now):
        while True:
            at = self.next
            due = self.due(at)
            if at in self.taken and not self.chords:
                if now < due:
                    return
            else:
                last = self.played[-1][0] if self.played else -1e9
                before = [self.due((c, g)) for c in (at[0] - 1, at[0]) for g in range(len(self.cell(c)))
                          if (c, g) < at]
                busy = last > max(before) - self.tol
                if now < due + (self.grace if busy else 0.0):
                    return
                mine = {n[1] for n in self.taken.get(at, [])}
                for q, dur in self.cell(at[0])[at[1]][1]:
                    if q in mine or now - self.last_on.get(q, -9) < self.tol:
                        continue
                    self.last_on[q] = now
                    if any(x[1] == q for x in self.offs):       # still sounding: end it first
                        self.offs = [x for x in self.offs if x[1] != q]
                        self.send(False, q)
                    self.send(True, q)
                    self.offs.append((now + dur, q))
                self.sounded[at] = now
            self.handled = due
            self.next = self.after(at)

    def over_loop(self, t, note):
        """The player plays while the loop runs: which group does the note belong to?"""
        if self.trial and self.trial[0] == self.open_cell:
            _, self.cells, self.first, self.new = self.trial    # the new part goes on
            self.trial = None
            self.resync(self.handled)
            self.log("goes on")
        c0 = int((t - self.t0) // self.length)
        at = self.sloppy(t, note[1], c0)
        if at:
            if at[0] >= self.open_cell:
                if at not in self.sounded or at in self.taken:
                    self.taken.setdefault(at, []).append(note)
            else:
                self.before.setdefault(at, []).append(note)
            return
        spots = [(abs(t - self.due((c, g))), (c, g)) for c in (c0 - 1, c0, c0 + 1)
                 for g in range(len(self.cell(c))) if c >= self.open_cell]
        err, at = min(spots) if spots else (9, None)
        if err > self.tol:
            self.extra.setdefault(max(c0, self.open_cell), []).append(note)
            return
        if at in self.sounded and at not in self.taken:         # the loop was faster
            pitches = [q for q, _ in self.cell(at[0])[at[1]][1]]
            if note[1] in pitches or self.sounded[at] is None:
                return
            for x in [x for x in self.offs if x[1] in pitches and not self.chords]:
                self.offs.remove(x)
                self.send(False, x[1])
        self.taken.setdefault(at, []).append(note)

    def sloppy(self, t, pitch, c0):
        """The loop's own note the player means: same pitch, not played yet in this pass, and
        near, seen from how late or early the player is lately. Just loose timing, no change."""
        if self.played[-2:-1] and t - self.played[-2][0] > self.length:
            self.lead = 0.0
        spots = []
        for c in range(max(c0 - 1, self.open_cell - 1), c0 + 2):
            for g, (_, group) in enumerate(self.cell(c)):
                mine = self.taken.get((c, g), []) + self.before.get((c, g), [])
                if any(q == pitch for q, _ in group) and all(n[1] != pitch for n in mine):
                    late = t - self.due((c, g))
                    spots.append((abs(late - self.lead), late, (c, g)))
        if not spots or min(spots)[0] > self.loose:
            return None
        _, late, at = min(spots)
        self.lead = max(-0.2, min(0.2, self.lead + 0.4 * (late - self.lead)))
        return at

    def what_sounded(self, c):
        """Cell c as it was heard, and whether it differs from the loop."""
        start, out = self.start_of(c), []
        for g, group in enumerate(self.cell(c)):
            mine = self.taken.get((c, g))
            if mine is None or {n[1] for n in mine} == {q for q, _ in group[1]}:
                out.append(group)
            elif self.chords:
                have = {q for q, _ in group[1]}
                out.append((group[0], group[1] + [(n[1], n[2] or 0.15) for n in mine if n[1] not in have]))
            else:
                out.append((group[0], [(n[1], n[2] or 0.15) for n in mine]))
        extra = [(self.snap(n[0] - start, 2), n[1], n[2] or 0.15) for n in self.extra.get(c, [])]
        out = sorted(out + [x for x in grouped(extra) if x[0] < self.length])
        return out, not same(out, self.cell(c), self.tol)

    def close_cell(self, c):
        cell, differs = self.what_sounded(c)
        self.history[c] = (cell, differs)
        self.history.pop(c - 2 * SIZES[-1], None)
        if len(self.cells) > 1:
            if differs and self.comes_back(c):
                self.log("LOOP       " + self.names())
            elif differs:
                self.cells[(c - self.first) % len(self.cells)] = cell
                self.log("changed    " + self.names())
        elif differs:
            if self.new and same(cell, self.new[-1], 1.5 * self.tol):
                cell = self.new[-1]
            self.new.append(cell)
            self.log(f"new part, pass {len(self.new)}")
        else:
            self.heard += 1
        self.before = {k: v for k, v in self.taken.items() if k[0] == c}
        for d in (self.taken, self.sounded):
            for k in [k for k in d if k[0] <= c]:
                del d[k]
        self.extra.pop(c, None)
        self.open_cell = c + 1
        self.resync(self.handled)

    def phrase(self):
        """The new passes as a layer over A: the cells of the longer loop, or None if they are a
        new section instead (one pass repeated, or A no longer in them)."""
        new, a = self.new, self.cells[0]
        unit = new
        for p in SIZES[::-1] + (1,):
            if len(new) >= 2 * p and all(
                    same(x, y, 1.5 * self.tol) for x, y in zip(new, new[p:])):
                unit = new[:p]
        if len(unit) < 2:
            return None
        kept = sum(any(abs(pos - x) < self.tol and {q for q, _ in g} <= {q for q, _ in h} for x, h in cell)
                   for cell in unit for pos, g in a)
        if kept < 0.6 * len(a) * len(unit):
            return None
        size = next((n for n in SIZES if n >= len(unit)), len(unit))
        return unit + [a] * (size - len(unit))

    def maybe_grow(self, c, now):
        """Is the new part complete? Yes, once the player has been quiet for half a pass; for a
        phrase of 4, 8 or 16 passes already when its first note should come again."""
        if not self.new or any(k[0] == c for k in self.taken) or self.extra.get(c):
            return
        into = now - self.start_of(c)
        early = False
        if into < 0.5 * self.length:
            if len(self.new) not in SIZES[1:] or into < self.grace:
                return
            cells = self.phrase()
            if not cells:
                return
            fresh = [pos for pos, g in cells[0] if not any(
                abs(pos - x) < self.tol and {q for q, _ in g} <= {q for q, _ in h} for x, h in self.cells[0])]
            if not fresh or into < min(fresh) + self.grace:
                return
            early = True
        cells = self.phrase()
        self.trial = (c, self.cells, self.first, self.new)
        if cells:
            self.first = c - len(self.new)
            self.cells = cells
        else:
            size = grown_size(self.heard, len(self.new))
            self.cells = [self.cells[0]] * (size - len(self.new)) + self.new
            self.first = c
        self.new = []
        self.resync(now - self.grace - 0.02 if early else self.handled)
        self.log("LOOP       " + self.names())

    def comes_back(self, c):
        """Cell c starts the same new part as the player's last one, some passes ago: loop from
        there to here. In between the player must have left the loop alone."""
        by_player = lambda k: self.history.get(k, (None, False))[1]
        if by_player(c - 1):
            return False
        k = c - 1
        while k in self.history and not by_player(k):
            k -= 1
        if k not in self.history:
            return False
        while by_player(k - 1):
            k -= 1
        if c - k > SIZES[-1] or not same(self.history[c][0], self.history[k][0], 1.5 * self.tol):
            return False
        self.cells = [self.history[x][0] for x in range(k, c)]
        self.first = c
        return True

    def resync(self, done):
        """The cells changed: find the next group to play, the first one due after `done`."""
        at = (self.next[0] - 1, 0)
        while self.due(at) <= done + 0.001:
            at = self.after(at)
        self.next = at

    def names(self):
        """The loop as letters, from the first riff on: A A A A B B B B."""
        kinds, out = [self.original], []
        for cell in self.cells:
            k = next((i for i, x in enumerate(kinds) if same(x, cell, 1.5 * self.tol)), None)
            if k is None:
                k = len(kinds)
                kinds.append(cell)
            out.append(chr(65 + k))
        for i in range(len(out)):                   # start with the A after a new part
            if out[i] == "A" and out[i - 1] != "A":
                out = out[i:] + out[:i]
                break
        return " ".join(out)
