#!/usr/bin/env python3
"""Record riffs from the SP-404MKII's chromatic mode over USB MIDI (docs/app1/topics/vamp.md).

    python3 app1/proto/vamp/record.py            record takes into app1/proto/vamp/riffs/
    python3 app1/proto/vamp/record.py --monitor  only print the notes that arrive

Per take: type a name, play the riff several times, then stop. After 4 s without notes the
take ends and the script asks how many beats the riff has (the right answer for the tests).
Linux only; uses the raw MIDI device and nothing beyond the standard library.
"""

import argparse
import glob
import json
import os
import re
import select
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SILENCE = 4.0


def find_device():
    for path in glob.glob("/proc/asound/card*/id"):
        with open(path) as f:
            if f.read().startswith("SP404MK"):
                card = re.search(r"card(\d+)", path).group(1)
                return f"/dev/snd/midiC{card}D0"
    sys.exit("No SP-404MKII found over USB.")


class Parser:
    """Raw MIDI bytes -> (on, channel 1..16, note, velocity), with running status."""

    def __init__(self):
        self.status, self.data = 0, []

    def feed(self, chunk):
        for b in chunk:
            if b >= 0xF8:               # clock and other real-time bytes, allowed anywhere
                continue
            if b >= 0x80:
                self.status, self.data = (b if b < 0xF0 else 0), []
                continue
            if not self.status:
                continue
            self.data.append(b)
            kind = self.status & 0xF0
            if len(self.data) == (1 if kind in (0xC0, 0xD0) else 2):
                data, self.data = self.data, []
                if kind in (0x80, 0x90):
                    yield kind == 0x90 and data[1] > 0, (self.status & 15) + 1, data[0], data[1]


def events(fd, silence=None):
    """Yield (time, on, channel, note, velocity); end after `silence` s without notes,
    counted from the first note and only while no note is held."""
    parser, last, held = Parser(), None, set()
    while True:
        ready = select.select([fd], [], [], 0.05)[0]
        now = time.monotonic()
        if ready:
            for on, ch, note, vel in parser.feed(os.read(fd, 256)):
                last = now
                (held.add if on else held.discard)((ch, note))
                yield now, on, ch, note, vel
        if silence and last and not held and now - last > silence:
            return


def drain(fd):
    while select.select([fd], [], [], 0)[0]:
        os.read(fd, 4096)


def record(fd):
    notes, open_notes, t0 = [], {}, None
    for t, on, ch, note, vel in events(fd, SILENCE):
        if on:
            t0 = t if t0 is None else t0
            entry = {"t": round(t - t0, 5), "note": note, "vel": vel, "ch": ch, "dur": None}
            notes.append(entry)
            open_notes[ch, note] = entry
            print(".", end="", flush=True)
        elif (ch, note) in open_notes:
            entry = open_notes.pop((ch, note))
            entry["dur"] = round(t - t0 - entry["t"], 5)
    print(f" {len(notes)} notes")
    return notes


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--monitor", action="store_true")
    ap.add_argument("--out", default=os.path.join(HERE, "riffs"))
    args = ap.parse_args()
    fd = os.open(find_device(), os.O_RDONLY | os.O_NONBLOCK)
    time.sleep(0.2)                     # notes played earlier arrive at once on opening
    drain(fd)
    if args.monitor:
        for t, on, ch, note, vel in events(fd):
            print(f"{t:12.4f}  {'on ' if on else 'off'}  ch {ch:2}  note {note:3}  vel {vel}", flush=True)
    os.makedirs(args.out, exist_ok=True)
    while True:
        name = re.sub(r"[^\w-]+", "-", input("\nName of the riff (empty = quit): ").strip())
        if not name:
            return
        path = os.path.join(args.out, name + ".json")
        if os.path.exists(path):
            print("That name exists already, pick another.")
            continue
        drain(fd)
        print("Play.", end=" ", flush=True)
        notes = record(fd)
        beats = input("Beats in one pass of the riff (empty = don't know, x = discard): ").strip()
        if beats.lower() == "x":
            continue
        try:
            beats = float(beats) if beats else None
        except ValueError:
            print("Not a number; saved without beats.")
            beats = None
        comment = input("Comment (sloppy, pickup, 3/4, ...): ").strip()
        with open(path, "w") as f:
            json.dump({"name": name, "beats": beats, "comment": comment, "notes": notes}, f, indent=1)
        print("Saved", path)


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print()
