"""Vamp's looper logic. Three rules:
  1. Play a riff twice and it loops (detect.py). Or, with `once` on, play it a single time and
     stop: after one bar of silence it loops (once.py). `meter` is the player's hint, 4, 3 or 0.
  2. What you play over the loop goes into it, at once, and comes back on the next round.
  3. The loop gets longer only by double(): A -> A A. Then change one half: A B.

Time comes from outside, so this runs live (live.py) and in tests (test_engine.py).
The loop is a list of cells, each one pass of the first riff; a cell is a list of Notes.
With recording off, the loop stays as it is and the player solos over it.
SINGLE: a note played together with a loop note replaces it. CHORD: it joins.
Playing the loop's own note, also a bit early or late, changes nothing.
"""

import math

import detect
import once as single

MAX_CELLS = 16


class Note:
    def __init__(self, pos, pitch, dur, done=-1, by=None):
        self.pos, self.pitch, self.dur = pos, pitch, dur
        self.done = done            # last pass in which it was played (or left to the player)
        self.by = by                # last pass in which the player played it

    def copy(self):
        return Note(self.pos, self.pitch, self.dur, self.done, self.by)


class Vamp:
    def __init__(self, send, log=lambda s: None, grace=0.06, quantize=0.5, params=None,
                 chords=False, once=False, meter=0):
        self.send, self.log = send, log         # send(on, pitch)
        self.grace, self.quantize, self.chords = grace, quantize, chords
        self.once, self.meter = once, meter
        self.params = params or detect.Params()
        self.clear()

    def clear(self):
        for _, q in getattr(self, "offs", []):
            self.send(False, q)
        self.rec = detect.Recognizer(self.params)
        self.played = []                        # player's notes [t, pitch, dur], until take over
        self.released = 0.0                     # when a key last came up
        self.raw = None                         # ONCE: the riff as played, until the loop is changed
        self.fix_length = False
        self.held = {}                          # pitch -> (when pressed, its new loop Note)
        self.check_at = None
        self.plan = None                        # ONCE: the Guess for what was played so far
        self.recording = True                   # off: what is played doesn't go into the loop
        self.cells = []                         # the loop; empty = still listening
        self.offs = []                          # [(time, pitch)] note-offs to come

    # --- input ---

    def note(self, t, on, pitch):
        if self.cells:
            if on and self.recording:
                self.over_loop(t, pitch)
            elif pitch in self.held:
                start, note = self.held.pop(pitch)
                note.dur = min(max(t - start, 0.03), 0.95 * self.length * len(self.cells))
        if on:
            self.played.append([t, pitch, None])
            del self.played[:-256]
            if not self.cells and self.recording:
                self.rec.hear(t, pitch)
                self.check_at = t + self.params.chord
        else:
            for n in reversed(self.played):
                if n[1] == pitch and n[2] is None:
                    n[2] = t - n[0]
                    break
            self.released = t
            if self.once and not self.cells and self.rec.notes:
                self.check_at = max(self.check_at or 0, t + self.params.chord)

    def set_recording(self, on):
        """Off: with a loop, solo over it; without one, practise and nothing starts a loop."""
        if self.cells:
            self.along = -1e9                   # don't wait for someone who solos
        else:
            self.clear()                        # on again: listen from here on
        self.recording = on

    def double(self, now):
        """x2. The pass that is playing stays in the first half."""
        if not self.cells or 2 * len(self.cells) > MAX_CELLS:
            self.log("x2: " + ("the loop is at its longest" if self.cells else "no loop yet"))
            return
        c = self.pass_at(now)
        self.first = c - (c - self.first) % len(self.cells)
        self.raw = None
        self.cells = self.cells + [[n.copy() for n in cell] for cell in self.cells]
        self.letters = 2 * self.letters
        self.log("x2         " + self.names())

    def tick(self, now):
        for t, q in [x for x in self.offs if x[0] <= now]:
            self.offs.remove((t, q))
            self.send(False, q)
        if self.cells:
            if self.fix_length:
                self.fix_length = False
                self.plan = single.guess(self.raw, self.meter, released=self.released)
                if self.plan:
                    self.rec.notes = self.raw
                    self.start_once(self.t0 + self.pass_at(now + 0.15) * self.length, now)
            self.play(now)
            if self.changed is not None and self.pass_at(now) > self.changed:
                self.changed = None
                self.log("changed    " + self.names())
        elif self.once:
            self.wait_for_end(now)
        elif self.check_at is not None and now >= self.check_at:
            self.check_at = None
            loop = self.rec.find()
            if loop:
                self.take_over(loop, now)

    # --- ONCE ---

    def set_once(self, on):
        self.once = on
        if not self.cells:
            self.clear()                        # start afresh: what was heard so far isn't the riff

    def set_meter(self, meter):
        """The hint. Also corrects a loop that is playing, as long as it is the bare riff."""
        self.meter = meter
        if not self.cells:
            self.check_at, self.plan = 0.0, None
        elif self.raw:
            self.fix_length = True              # in tick, which knows the time

    def wait_for_end(self, now):
        """The riff, up to its last bar line, then one bar of silence, then the loop. A note during
        the silence means that the riff goes on."""
        notes = self.rec.notes
        if not notes or any(n[2] is None for n in self.played):
            return
        quiet = now - notes[-1][0]
        if self.check_at is not None and now >= self.check_at and quiet > 0.3:
            self.check_at = None
            self.plan = single.guess(notes, self.meter, released=self.released)
        if self.plan is None:
            if quiet > 4:                       # a few stray notes: forget them
                self.rec.notes, self.played = [], []
        elif self.starts_in(now) < 0.05:
            self.start_once(notes[0][0] + self.plan.length * (1 + self.plan.meter / self.plan.beats), now)

    def starts_in(self, now):
        g = self.plan
        return self.rec.notes[0][0] + g.length * (1 + g.meter / g.beats) - now

    def start_once(self, at, now):
        """Loop what was played, with beat 1 at `at`."""
        g, first = self.plan, self.rec.notes[0][0]
        raw = list(self.rec.notes)
        self.take_over(detect.Loop(g.length, 1.0, first, g.beats, [(t - first, q) for t, q in raw], now, first), now)
        self.t0 += at - first
        self.along = -1e9                       # nobody plays along: start in time
        self.raw = raw
        c = self.pass_at(now)
        for n in self.cells[0]:
            n.done = c if self.due(c, n) < now - 0.02 else c - 1

    # --- the loop ---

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

    def snap(self, pos, finer=1):
        """Pull a position towards the grid (added notes may lie between the riff's steps)."""
        step = self.length / self.beats / self.parts / finer
        return pos + self.quantize * (round(pos / step) * step - pos)

    def take_over(self, loop, now):
        self.length, self.beats, self.t0 = loop.length, loop.beats, loop.one
        shift = self.find_grid([x for x, _ in loop.notes])
        self.t0 += shift
        self.first = 0                          # a pass in which cell 0 plays
        c, cell, last = self.pass_at(now), [], None
        for raw, q in sorted(loop.notes):
            raw -= shift
            durs = [(abs((t - self.t0 - raw + self.length / 2) % self.length - self.length / 2), -t, d)
                    for t, p, d in self.played if p == q and d is not None]
            dur = min(durs)[2] if durs and min(durs)[0] < 0.2 else 0.15
            if last is None or raw - last >= 0.05:          # notes of one chord stay together
                last, pos = raw, self.snap(raw)
            note = Note(pos, q, min(dur, 0.95 * self.length), c - 1)
            if self.due(c, note) < now - 0.02:
                note.done = c                   # the player has just played it
            cell.append(note)
        steps = sorted({n.pos for n in cell})
        gaps = [b - a for a, b in zip(steps, steps[1:]) if b - a > 0.06] or [0.25]
        self.usual = sorted(gaps)[len(gaps) // 2]
        self.tol = min(0.1, 0.30 * min(gaps))   # this near = played together
        self.lead = 0.0                         # how late (+) or early (-) the player is lately
        self.along = now                        # when the player last played a note of the loop
        self.changed = None                     # the pass the player changed, until it is logged
        self.cells = [cell]
        self.letters = ["A"]                    # a name for each cell
        self.log(f"TAKE OVER  {60 * self.beats / self.length:.0f} BPM, {self.beats} beats")

    def pass_at(self, t):
        return math.floor((t - self.t0) / self.length)

    def cell(self, c):
        return self.cells[(c - self.first) % len(self.cells)]

    def due(self, c, note):
        return self.t0 + c * self.length + note.pos

    def play(self, now):
        c0 = self.pass_at(now)
        # A player who plays along may be late: wait a moment, so that nothing sounds twice.
        wait = self.grace if now - self.along < 1.5 * self.usual + self.grace else 0.0
        for c in (c0 - 1, c0, c0 + 1):
            for n in self.cell(c):
                late = now - self.due(c, n)
                if n.done >= c or late < wait:
                    continue
                n.done = c
                if late > 0.25:                 # missed, for example after a pause
                    continue
                if any(q == n.pitch for _, q in self.offs):     # still sounding: end it first
                    self.silence(n.pitch)
                self.send(True, n.pitch)
                self.offs.append((now + n.dur, n.pitch))

    def silence(self, pitch):
        if any(q == pitch for _, q in self.offs):
            self.offs = [x for x in self.offs if x[1] != pitch]
            self.send(False, pitch)

    def over_loop(self, t, pitch):
        c0 = self.pass_at(t)
        near = [(t - self.due(c, n), c, n) for c in (c0 - 1, c0, c0 + 1) for n in self.cell(c)]

        # The loop's own note? Someone who plays along may be looser than someone who adds a note.
        along = t - self.along < 2.5 * self.usual
        if not along:
            self.lead = 0.0
        window = min(0.2, 0.8 * self.usual) if along else min(0.1, 0.4 * self.usual)
        own = [x for x in near if x[2].pitch == pitch and (x[2].by is None or x[2].by < x[1])]
        if own:
            late, c, n = min(own, key=lambda x: abs(x[0] - self.lead))
            if abs(late - self.lead) < window:
                self.lead = max(-0.2, min(0.2, self.lead + 0.4 * (late - self.lead)))
                self.along = t
                n.by = n.done = c
                return

        # A new note: on a step of the loop, or between two.
        late, c, n = min(near, key=lambda x: abs(x[0])) if near else (9, c0, None)
        if abs(late) < self.tol:
            pos = n.pos
            if not self.chords:
                for x in [x for x in self.cell(c) if abs(x.pos - pos) < 0.05 and x.by != c]:
                    self.cell(c).remove(x)
                    self.silence(x.pitch)
        else:
            c, pos = c0, self.snap(t - self.t0 - c0 * self.length, 2)
        self.raw = None
        new = Note(pos, pitch, 0.15, c, c)
        self.cell(c).append(new)
        self.held[pitch] = (t, new)
        self.changed = c
        self.rename((c - self.first) % len(self.cells))

    def rename(self, i):
        """Cell i was changed: which letter does it have now? The others keep theirs."""
        if len(self.cells) == 1:
            return                              # the only riff there is stays A
        rest = [x for j, x in enumerate(self.letters) if j != i]
        twin = next((self.letters[j] for j, cell in enumerate(self.cells)
                     if j != i and self.same(cell, self.cells[i])), None)
        if twin:
            self.letters[i] = twin
        elif self.letters[i] == "A" or self.letters[i] in rest:
            self.letters[i] = next(x for x in map(chr, range(66, 91)) if x not in rest)

    def same(self, a, b):
        key = lambda n: (n.pitch, n.pos)
        return len(a) == len(b) and all(
            x.pitch == y.pitch and abs(x.pos - y.pos) < 1.5 * self.tol
            for x, y in zip(sorted(a, key=key), sorted(b, key=key)))

    def names(self, mark=None):
        """The loop as letters, A A A B; `mark` = the pass to put in brackets."""
        if mark is None:
            return " ".join(self.letters)
        i = (mark - self.first) % len(self.cells)
        return "".join(f"[{x}]" if j == i else f" {x} " for j, x in enumerate(self.letters))

    def status(self, now):
        """One line for the display."""
        if self.cells:
            return self.names(self.pass_at(now)) + ("" if self.recording else "   REC OFF, solo")
        if not self.once or not self.plan:
            return ""
        g = self.plan
        left = math.ceil(self.starts_in(now) / (g.length / g.beats))
        count = f"  starts in {left}" if left <= g.meter else ""
        return f"{60 * g.beats / g.length:.0f} BPM, {g.beats // g.meter} x {g.meter}/4{count}"
