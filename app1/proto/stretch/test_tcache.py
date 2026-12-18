#!/usr/bin/env python3
"""The splice-decision cache, step 1 (time-stretch.md, "Splice-decision cache"): on the C stretcher
(app1/payload/tsx.c), recording a note's splice list doesn't change its output; replaying the list
gives the live output bit for bit; a list that ran out of room replays its part and the planner goes
on live from its end, again bit for bit.

    python3 app1/proto/stretch/test_tcache.py
"""
import ctypes
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tsx_c  # noqa: E402

HEADER = 8                                  # int32 words before the records (TsxList)
RECORD = 4                                  # TsxSplice: at, jump, dt, corr


class SpliceList:
    def __init__(self, cap):
        self.buf = np.zeros(HEADER + RECORD * cap, dtype=np.int32)
        self.buf[1] = cap

    n = property(lambda self: int(self.buf[0]))
    end_at = property(lambda self: int(self.buf[2]))
    full = property(lambda self: bool(self.buf[7]))

    def copy(self):
        c = SpliceList(0)
        c.buf = self.buf.copy()
        return c


_host_list = ctypes.c_void_p.in_dll(tsx_c._lib, "tsx_host_list")


def run(x, semis, ratio, lst=None):
    _host_list.value = lst.buf.ctypes.data if lst is not None else None
    try:
        return tsx_c.stretch_c(x, semis, ratio)
    finally:
        _host_list.value = None


SR = 48000


def material():
    """Synthetic (this test must run anywhere): a tone, a chord, a beat of noise hits, a gliding voice."""
    rng = np.random.default_rng(1)
    t = np.arange(SR * 4) / SR
    tone = 0.5 * np.sin(2 * np.pi * 220 * t)
    chord = sum(0.2 * np.sin(2 * np.pi * f * t) for f in (220.0, 277.18, 329.63, 440.0))
    beat = np.zeros_like(t)
    for k, at in enumerate(np.arange(0, 4, 0.25)):
        i = int(at * SR)
        n = min(SR // 5, len(t) - i)
        hit = rng.standard_normal(n) * np.exp(-np.arange(n) / (SR * (0.02 if k % 2 else 0.06)))
        beat[i:i + n] += 0.6 * hit
    f = 180 * (1 + 0.03 * np.sin(2 * np.pi * 5 * t)) * (1 + 0.3 * t / 4)
    voice = 0.4 * np.sign(np.sin(2 * np.pi * np.cumsum(f) / SR)) * (0.6 + 0.4 * np.sin(2 * np.pi * 1.5 * t))
    stereo = np.stack([beat, 0.5 * beat + 0.3 * tone], axis=1)
    to16 = lambda v: np.clip(v * 32767, -32767, 32767).astype(np.int16)     # noqa: E731
    return {"tone": to16(tone), "chord": to16(chord), "beat": to16(beat), "voice": to16(voice),
            "stereo": to16(stereo)}


def main():
    bad = 0
    for name, x in material().items():
        for semis, ratio in ((12, 1.0), (7, 1.0), (-5, 1.0), (3.5, 0.8), (-12, 1.25)):
            live = run(x, semis, ratio)
            lst = SpliceList(4096)
            rec = run(x, semis, ratio, lst)
            whole = lst.copy()
            rep = run(x, semis, ratio, whole)
            ok = np.array_equal(live, rec) and np.array_equal(live, rep)
            why = [] if ok else [f"record {np.array_equal(live, rec)}, replay {np.array_equal(live, rep)}"]
            n = lst.n
            for cap in sorted({0, 1, n // 3, n // 2, n - 1}):     # a list that ran out of room
                if cap < 0 or cap >= n:
                    continue
                part = SpliceList(cap)
                run(x, semis, ratio, part)
                if not part.full and cap < n:
                    ok, why = False, why + [f"cap {cap}: not full"]
                    continue
                again = run(x, semis, ratio, part.copy())
                if not np.array_equal(live, again):
                    d = np.nonzero(np.any(live[:len(again)] != again[:len(live)], axis=1))[0]
                    ok, why = False, why + [f"cap {cap} (end {part.end_at}): differs from {d[0] if len(d) else 'length'}"]
            print(f"{name:10} {semis:+5} st ratio {ratio:4}: {n:4} splices  {'ok' if ok else 'FAILED ' + '; '.join(why)}")
            bad += not ok
    # control: a list with one jump changed must not replay the live output (the test can fail)
    x = material()["voice"]
    live = run(x, 12, 1.0)
    lst = SpliceList(4096)
    run(x, 12, 1.0, lst)
    lst.buf[HEADER + RECORD * (lst.n // 2) + 1] += 7
    ok = not np.array_equal(live, run(x, 12, 1.0, lst))
    print(f"{'control: one jump changed by 7 samples':48} {'ok (output differs)' if ok else 'FAILED (no difference)'}")
    bad += not ok
    print(f"{bad} FAILED" if bad else "all ok")
    return bad


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
