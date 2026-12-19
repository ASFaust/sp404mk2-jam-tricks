"""Plus splice-decision cache (tcache.c) in the emulator, a probe rather than a pass/fail test.

Records a tone (fed over the link's audio input; a silent input leaves sampling at "WAIT") onto
pad PAD (argv[1], default 2), sets its VARI to Plus (SHIFT + 4 single wheel clicks on the
PITCH/SPEED panel: VINYL -> Off -> Backing -> Ensemble -> Plus), plays it three times, raises PITCH
with CTRL 2 and plays it twice more, printing the cache arena in AUDIO_RAM after each note and the
voices' Plus state while it plays. With SP404_WAV set, the output is recorded and "MARK" lines give
its size after each note: app1/emu/cmp_notes.py WAV MARKS... compares the notes.

Image: make_image.py --only no-efx-timeout,scale-pads,chrom-voices,vari4-stretch IMAGE (edit the path
below). Findings 2026-12-19: docs/app1/backlog.md, "Plus splice-decision cache"."""
import math, os, struct, sys, threading, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from emu import Unit
AUDIO_RAM = 0x83CC0000
PAD = sys.argv[1] if len(sys.argv) > 1 else '2'
import os
SLOT = 0x2000

def show(u, tag, rows=None):
    print("==", tag, "page", u.page())
    for r in (u.screen() if rows is None else u.screen()[rows]):
        r = r.replace(".", " ").rstrip()
        if r: print(r[:128])

PADREC = 0x82E2CD08 + 0xD0 + 0xAC * (int(PAD) - 1)
last = {}
def padrec(u, tag):
    b = u.read(PADREC, 0xAC)
    words = struct.unpack("<43I", b)
    prev = last.get("p")
    if prev is None: print("pad0", tag, " ".join("%x" % w for w in words))
    else: print("pad0", tag, "changed:", {hex(4*i): (hex(prev[i]), hex(w)) for i, w in enumerate(words) if w != prev[i]})
    last["p"] = words
    print("   VARI word +0x28 = %#x -> VARI %d" % (words[10], (words[10] & 7) >> 1))

def arena(u, tag):
    magic, slots, tick = struct.unpack("<III", u.read(AUDIO_RAM, 12))
    print("--", tag, "magic %08x slots %d tick %d" % (magic, slots, tick))
    used = []
    for i in range(3):
        print("   raw slot %d:" % i, u.read(AUDIO_RAM + SLOT * (1 + i), 64).hex())
    import collections
    blob = u.read(AUDIO_RAM, 0x2000 * 8)
    print("   nonzero bytes in first 8 slots' room:", sum(1 for x in blob if x))
    if magic != 0x54434831:
        return used
    for i in range(min(slots, 360)):
        b = u.read(AUDIO_RAM + SLOT * (1 + i), 64)
        pad, rate, ratio, nch, rh, hh, usedt, _ = struct.unpack("<iIIIIIII", b[:32])
        n, cap, end_at, holdoff, pre_skip, oi, rej, full = struct.unpack("<iiiiiifi", b[32:64])
        if usedt:
            used.append((i, pad, rate, struct.unpack("<f", struct.pack("<I", ratio))[0], nch, rh, hh, usedt, n, cap, end_at, full))
            print("   slot %d pad %d rate_q14 %d ratio %.4f nch %d rec %08x head %08x used %d | n %d cap %d end_at %d full %d"
                  % used[-1])
    return used

ST = 0x2023F000
def play_poll(u, tag, hold=1.5, total=4.0):
    u.analog(PAD, 40); t0 = time.time(); released = False; prev = {}
    while time.time() - t0 < total:
        if not released and time.time() - t0 > hold:
            u.analog(PAD, 4095); released = True
        blob = u.read(ST, 32 * 0x328)
        for i in range(32):
            b = blob[i * 0x328:(i + 1) * 0x328]
            marker, = struct.unpack_from("<i", b, 0x4C)
            out_n, li, rate0, lst = struct.unpack_from("<iiII", b, 0x15C)
            ratio0, = struct.unpack_from("<f", b, 0x170)
            cur = (marker, lst, rate0, ratio0)
            if prev.get(i) != cur:
                print("  %s t=%.2f voice %d marker %#x out_n %d li %d list %#x rate0 %d ratio0 %.4f" % (tag, time.time() - t0, i, marker & 0xffffffff, out_n, li, lst, rate0, ratio0))
                prev[i] = cur
        time.sleep(0.03)

class Tone(threading.Thread):
    def __init__(self, u):
        super().__init__(daemon=True); self.u = u; self.on = True
    def run(self):
        ph = 0.0; t0 = time.time(); sent = 0
        while self.on:
            fr = []
            for _ in range(256):
                v = int(12000 * math.sin(ph) + 6000 * math.sin(ph * 2.7)); ph += 2 * math.pi * 220 / 48000
                fr.append(struct.pack("<hh", v, v))
            self.u._send(0x85, b"".join(fr)); sent += 256
            ahead = sent / 48000 - (time.time() - t0)
            if ahead > 0.05: time.sleep(ahead - 0.05)

_slock = threading.Lock()
_orig = Unit._send
def _send(self, t, payload):
    with _slock: _orig(self, t, payload)
Unit._send = _send

with Unit(os.environ.get("SP404_IMAGE", "/tmp/claude-0/s/555503039693/scratchpad/plus.bin")) as u:
    u.boot()
    arena(u, "after boot"); padrec(u, "boot")
    tone = Tone(u); tone.start()
    u.press("REC", after=1.0)
    u.pad(PAD, after=2.5)
    show(u, "recording?", slice(0, 12))
    u.press("REC", after=2.0)
    tone.on = False; time.sleep(0.3)
    
    u.wait(5); show(u, "5 s after stopping", slice(0, 12)); padrec(u, "after recording")
    for _ in range(10):
        if u.page() == 1: break
        u.press("EXIT", after=1.5)
    print("page", u.page())
    # VARI -> Plus on pad 1
    for _ in range(10):
        u.press("PITCH/SPEED", after=2.0)
        print("pitch page", u.page(), "pad0 +4", hex(u.u32(0x82E2CD08 + 0xD4)))
        if u.page() == 4: break
    u.key("SHIFT", True); time.sleep(0.4)
    
    for _ in range(4): u.turn(1, after=0.8)
    print("VARI word", hex(u.u32(0x82E2CD08 + 0xAC * (int(PAD) - 1) + 0xF8)), "VINYL", u.u32(0x82E2CD08 + 0xAC * (int(PAD) - 1) + 0x114))
    u.key("SHIFT", False); time.sleep(0.3)
    u.press("EXIT", after=1.0)
    print("page", u.page()); padrec(u, "after VARI")
    a0 = arena(u, "before playing")
    print("MARK start", os.path.getsize(os.environ["SP404_WAV"]))
    for k in range(3):
        play_poll(u, "play%d" % (k + 1)); u.wait(2)
        arena(u, "after play %d" % (k + 1)); print("MARK play", k + 1, os.path.getsize(os.environ["SP404_WAV"]))
    # another pitch: chromatic, pad 5 one semitone up from pad 1's note? use PITCH knob instead
    u.press("PITCH/SPEED", after=1.5)
    u.knob("CTRL 2", 1500); u.knob("CTRL 2", 1500)
    u.press("EXIT", after=1.0)
    for k in range(2):
        play_poll(u, "pitched%d" % (k + 1)); u.wait(2)
        arena(u, "after pitched play %d" % (k + 1)); print("MARK pitched", k + 1, os.path.getsize(os.environ["SP404_WAV"]))
