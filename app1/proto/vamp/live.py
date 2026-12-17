#!/usr/bin/env python3
"""Vamp live: play the SP-404MKII in chromatic mode, the PC loops your riff through the SP.

    python3 app1/proto/vamp/live.py [--quantize 0.5] [--grace 0.06]

Notes come and go over USB MIDI, channel 16; the firmware stays as it is.
Play a riff twice and it loops; what you play over it goes into the loop.
With ONCE (key o) play it a single time and stop: it loops after one bar of silence.
Keys: m = hint for ONCE: AUTO, 4/4 or 3/4, also corrects a loop that has just started,
x = x2, the loop gets twice as long (A -> A A; then change one half: A B),
r = recording off / on, to solo over the loop without changing it,
Enter = clear and listen again, q = quit (both stop the loop), c = SINGLE / CHORD:
whether a note played together with a loop note replaces it or joins it.
The last line shows the loop, with the pass that is playing in brackets.
Only notes 36..60 can be played back over MIDI; others are moved by octaves.
"""

import argparse
import os
import select
import sys
import termios
import time
import tty

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import engine  # noqa: E402
import record  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--quantize", type=float, default=0.5, help="0 = as played, 1 = on the grid")
    ap.add_argument("--grace", type=float, default=0.06, help="s the loop waits for a busy player")
    ap.add_argument("--chords", action="store_true", help="start in CHORD instead of SINGLE")
    ap.add_argument("--once", action="store_true", help="start in ONCE instead of TWICE")
    a = ap.parse_args()
    fd = os.open(record.find_device(), os.O_RDWR | os.O_NONBLOCK)
    time.sleep(0.2)
    record.drain(fd)
    sent, moved, shown = {}, set(), None

    def send(on, pitch):
        note = pitch
        while note > 60:
            note -= 12
        while note < 36:
            note += 12
        if note != pitch and pitch not in moved:
            moved.add(pitch)
            log(f"(note {pitch} is out of MIDI range, played as {note})")
        sent[note] = time.monotonic()
        os.write(fd, bytes((0x9F, note, 127) if on else (0x8F, note, 64)))

    def log(text):
        nonlocal shown
        shown = None                            # print the loop again below
        print(f"\r\033[K{time.monotonic() - t0:7.2f}  {text}", flush=True)

    t0 = time.monotonic()
    vamp = engine.Vamp(send, log, a.grace, a.quantize, chords=a.chords, once=a.once)
    parser = record.Parser()
    old = termios.tcgetattr(sys.stdin)
    print("Listening. x = x2, r = recording off/on (solo), Enter = clear, c = SINGLE/CHORD, q = quit,")
    print("o = play the riff TWICE/ONCE, m = hint for ONCE: AUTO, 4/4, 3/4.")
    log("NOTES: " + ("CHORD" if vamp.chords else "SINGLE") + ", RIFF: " + ("ONCE" if vamp.once else "TWICE"))
    try:
        tty.setcbreak(sys.stdin)
        while True:
            ready = select.select([fd, sys.stdin], [], [], 0.001)[0]
            now = time.monotonic()
            if fd in ready:
                for on, ch, note, _ in parser.feed(os.read(fd, 256)):
                    if ch == 16 and not (on and now - sent.get(note, -1) < 0.012):  # not our echo
                        vamp.note(now, on, note)
            if sys.stdin in ready:
                key = sys.stdin.read(1)
                if key in ("q", ""):
                    return
                if key == "x":
                    vamp.double(now)
                if key == "c":
                    vamp.chords = not vamp.chords
                    log("NOTES: " + ("CHORD, new notes join" if vamp.chords else "SINGLE, new notes replace"))
                if key == "r":
                    vamp.set_recording(not vamp.recording)
                    log(f"REC {'ON' if vamp.recording else 'OFF, solo freely' if vamp.cells else 'OFF, practise freely'}")
                if key == "o":
                    vamp.set_once(not vamp.once)
                    log("RIFF: " + ("ONCE, play it and stop" if vamp.once else "TWICE, it loops when it repeats"))
                if key == "m":
                    vamp.set_meter({0: 4, 4: 3, 3: 0}[vamp.meter])
                    log("METER: " + (f"{vamp.meter}/4" if vamp.meter else "AUTO"))
                if key == "\n":
                    vamp.clear()
                    log("cleared, listening")
            vamp.tick(now)
            status = vamp.status(now)
            if status != shown:
                shown = status
                print(f"\r\033[K         {status}", end="", flush=True)
    except KeyboardInterrupt:
        pass
    finally:
        vamp.clear()
        termios.tcsetattr(sys.stdin, termios.TCSADRAIN, old)


if __name__ == "__main__":
    main()
