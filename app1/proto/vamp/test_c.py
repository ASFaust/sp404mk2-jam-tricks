#!/usr/bin/env python3
"""Runs the SP's C code (app1/payload/vamp_engine.c, vamp_find.c) on the PC: compares its recognizer
with detect.py on generated riffs, then puts it through test_engine.py.

    python3 app1/proto/vamp/test_c.py
"""
import ctypes
import os
import random
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import detect  # noqa: E402
import engine  # noqa: E402
import riffs  # noqa: E402
import test_beats  # noqa: E402
import test_engine  # noqa: E402

PAYLOAD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "payload")
HOST = r"""
#include "vamp_state.h"
struct vamp vamp_state;
static void (*cb)(int, int, int, int);
void vamp_send(int on, int pad, int note, int vel) { cb(on, pad, note, vel); }
void host_init(void (*f)(int, int, int, int)) { cb = f; vamp_defaults(); vamp_reset(0); vamp_undo_clear(); }
void host_chords(int on) { V->chords = on; }
int host_get(int what) {
    if (what >= 3000) return T->notes[what - 3000].raw;
    if (what >= 2000) return T->notes[what - 2000].note;
    if (what >= 1000) return T->notes[what - 1000].pos;
    switch (what) { case 0: return T->bars; case 1: return T->length; case 2: return T->t0;
    case 3: return T->beats; case 4: return T->first; case 5: return T->n; case 6: return V->recording;
    case 7: return V->found_ready; case 8: return V->found.length; case 9: return V->found.one;
    case 10: return V->found.beats; case 11: return V->found.n; case 12: return T->per_beat;
    case 13: return V->want_swing; case 14: return V->want_grid; case 15: return V->track; case 16: return V->beat; case 17: return V->looping; default: return T->letters[what - 100]; } }
void host_set(int once, int meter, int quant) { V->want_once = once; V->want_meter = meter; V->want_quant = quant; }
void host_rec(void) { V->rec_asked++; }
void host_swing(int s) { V->want_swing = s; }
void host_grid(int g) { V->want_grid = g; }
void host_double(void) { V->double_asked++; }
void host_undo(void) { V->undo_asked++; }
void host_clear(void) { V->cmd_clear = 1 + V->track; }
void host_clear_track(int k) { V->cmd_clear = 1 + k; }
void host_clear_all(void) { V->cmd_clear = CLEAR_ALL; }
void host_forget(void) { V->forget_asked++; }
void host_rest(int t) { V->rest_t = t; V->rest_asked++; }
void host_track(int k) { V->want_track = k; }
void host_mute(int bits) { V->muted = bits; }
int host_track_n(int k) { return V->tracks[k].n; }
int host_undo_n(void) { return V->undo_n; }
/* n notes in one cell, saved k times: the journal keeps what fits, and gives back the newest first */
int host_stress(int n, int k) {
    T->bars = 1; T->length = 24000; T->t0 = 0; T->first = 0; T->beats = 4; T->per_beat = 1; V->beat = 6000; T->quant = 0; T->swing = 50; T->grid = 0;
    for (int s = 0; s < k; s++) {
        T->n = n;
        for (int i = 0; i < n; i++) { T->notes[i].pos = T->notes[i].raw = s * 1000 + i; T->notes[i].finer = 1; T->notes[i].note = 1; T->notes[i].bar = 0; }
        vamp_undo_save();
    }
    int got = 0;
    for (int s = k - 1; vamp_undo(0); s--, got++)
        if (T->n != n || T->notes[0].pos != s * 1000 || T->notes[n - 1].pos != s * 1000 + n - 1) return -1 - got;
    return got;
}
void host_unfound(void) { V->found_ready = 0; }
int host_sum(void) { int s = 0; for (int i = 0; i < T->n; i++) s += (T->notes[i].pos + 7 * T->notes[i].note) * (1 + T->notes[i].bar); return s; }
int host_size(void) { return sizeof(struct vamp); }
"""
tmp = tempfile.mkdtemp()
with open(os.path.join(tmp, "host.c"), "w") as f:
    f.write(HOST)
subprocess.run(["gcc", "-O2", "-g", "-Wall", "-Wextra", "-shared", "-fPIC", "-DVAMP_HOST", "-I", PAYLOAD,
                "-fsanitize=undefined", "-fno-sanitize-recover=all", "-static-libubsan",
                os.path.join(tmp, "host.c"), os.path.join(PAYLOAD, "vamp_engine.c"),
                os.path.join(PAYLOAD, "vamp_find.c"), os.path.join(PAYLOAD, "vamp_undo.c"), "-o", os.path.join(tmp, "v.so")], check=True)
lib = ctypes.CDLL(os.path.join(tmp, "v.so"))
CB = ctypes.CFUNCTYPE(None, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int)
TK = 24000
tk = lambda t: int(t * TK + 0.5)


class CVamp:
    """The C code with the interface of engine.Vamp that the tests use."""
    def __init__(self, send, log=None, chords=False, once=False, meter=0, **kw):
        self.cb = CB(lambda on, pad, note, vel: send(bool(on), note))
        lib.host_init(self.cb)
        self.log, self.sum = log, None
        lib.host_chords(int(chords))
        self.once, self.meter = once, meter
        lib.host_set(int(once), meter, 50)

    def note(self, t, on, pitch):
        lib.vamp_note(tk(t), int(on), 5, pitch, 100)

    def tick(self, now):
        if round(now * 1000) % 10 == 0:         # the panel task's tick
            lib.vamp_find_poll(tk(now))
        lib.vamp_tick_engine(tk(now))
        if lib.host_get(0):
            new = lib.host_sum()
            if self.log and self.sum not in (None, new):
                self.log("changed")
            self.sum = new

    def double(self, now):
        lib.host_double()

    def edit(self, now, op, cell, direction=0):
        return lib.vamp_edit(op, cell, direction, tk(now))

    def undo(self, now):
        lib.host_undo()

    def clear(self, now):
        lib.host_clear()

    def clear_all(self, now):
        lib.host_clear_all()

    def clear_track(self, now, k):          # DEL + BANK
        lib.host_clear_track(k)

    def delete(self, now, pitch):           # DEL + pad: the notes of that key leave the selected track
        return lib.vamp_delete_key(5, pitch)

    def rest(self, now):                    # SUB PAD in RESTS: from the panel task
        lib.host_rest(tk(now))

    def forget(self, now):                  # START/END
        lib.host_forget()

    def swing(self, now, s):                # CTRL 1 on a track with notes
        lib.host_swing(s)

    def grid(self, now, g):                 # CTRL 2: GRID_AUTO 0, 4, 4.3, 8, 8.3, 16, 16.3, 32
        lib.host_grid(g)

    def track(self, now, k):
        lib.host_track(k)

    def mute(self, now, bits):
        lib.host_mute(bits)

    def set_meter(self, meter):
        self.meter = meter
        lib.host_set(int(self.once), meter, 50)

    def set_recording(self, on):
        if on != self.recording:
            lib.host_rec()

    cells = property(lambda s: range(lib.host_get(0)))
    length = property(lambda s: lib.host_get(1) / TK)
    beats = property(lambda s: lib.host_get(3))
    t0 = property(lambda s: lib.host_get(2) / TK)
    recording = property(lambda s: bool(lib.host_get(6)))
    letters = property(lambda s: [chr(65 + lib.host_get(100 + i)) for i in range(lib.host_get(0))])

    def names(self):
        return " ".join(self.letters)


def c_take_over(notes):
    lib.host_init(CB(lambda *a: None))
    for k, (t, q) in enumerate(notes):
        pad, note = (int(q) - detect.PAD, 255) if q >= detect.PAD else (5, int(q))
        lib.vamp_note(tk(t), 1, pad, note, 100)
        if k + 1 < len(notes) and notes[k + 1][0] - t < 0.05:
            continue
        lib.vamp_find_poll(tk(t + 0.06))
        if lib.host_get(7):
            return lib.host_get(8) / TK, lib.host_get(10), lib.host_get(9) / TK, lib.host_get(11)
    return None


if __name__ == "__main__":
    print("state:", lib.host_size(), "bytes")
    same = other = 0
    beats = [(f"{name} {bpm} {seed}", test_beats.perform(beat, bpm, random.Random(seed), .025, .03))
             for name, beat in test_beats.BEATS.items() for bpm in (80, 110, 140) for seed in range(6)]
    for name, notes in [(c.name, c.notes) for c in riffs.cases(11, 150)] + beats:
        py, c = detect.take_over(notes), c_take_over(notes)
        p = py and (py.length, py.beats, py.one, len(py.notes))
        ok = (p is None and c is None) or (p and c and abs(p[0] - c[0]) < 0.002 and p[1] == c[1]
                                           and abs(p[2] - c[2]) < 0.002 and p[3] == c[3])
        same, other = same + bool(ok), other + (not ok)
        if not ok and other <= 6:
            print("  differs:", name, p, c)
    print(f"recognizer: {same} riffs the same as detect.py, {other} different")
    engine.Vamp = CVamp
    sys.exit(test_engine.main() if hasattr(test_engine, "main") else 0)
