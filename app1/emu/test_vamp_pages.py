"""Vamp in the emulator: keys that go to Roland's pages come back to Vamp, the screen is never left
blank, BUS FX toggles as on the top screen. Each test boots its own unit; they run in parallel.

    SP404_QEMU=... SP404_EMMC=... python test_vamp_pages.py [IMAGE] [--only NAME,...]

IMAGE defaults to a fresh build of the patches below (make_image.py --only ...). Prints one line per
test and "N FAILED" or "all passed"; exit status 1 on any failure.
"""
import argparse
import os
import subprocess
import sys
import tempfile
import time
import traceback
from concurrent.futures import ThreadPoolExecutor

from emu import Unit
from vamp_layout import BASE, layout

L = layout()


def vamp_u8(u, field):
    return u.u8(BASE + L[field])


def track_n(u, k=0):
    return u.u32(BASE + L["tracks"] + k * L["vtrack_size"] + L["track_n"])


def riff(u, pads, step=0.25, times=2):
    """Play PADS evenly, STEP seconds apart, TIMES over. Hits are held 80 ms: shorter ones get lost
    when the emulator runs slower than real time (several units at once)."""
    t0 = time.time()
    for i in range(times * len(pads)):
        while time.time() < t0 + i * step:
            time.sleep(0.001)
        u.analog(pads[i % len(pads)], 40)
        time.sleep(0.08)
        u.analog(pads[i % len(pads)], 4095)

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PATCHES = "no-efx-timeout,scale-pads,chrom-voices,vamp"
TOP, VAMP, CHROMATIC = 1, 93, 0x18
LIGHTS = 0x82E015DC                     # pick store 0x32: the pad lights' mode (1 top, 0x1E chromatic)


class Fail(Exception):
    pass


def check(cond, what):
    if not cond:
        raise Fail(what)


def settle(u, seconds=3.0):
    """Let pop-ups run out; Vamp redraws when they go."""
    u.wait(seconds)


def vamp(u):
    """Boot, open Vamp; returns the lit pixel count of Vamp's empty screen."""
    u.boot(120)
    u.combo("B/G", "C/H", after=3)
    check(u.page() == VAMP, "BANK B + BANK C: page %d, not Vamp's" % u.page())
    base = u.lit()
    check(base > 300, "Vamp's screen is nearly blank (%d lit)" % base)
    return base


def back_to_vamp(u, base, how):
    settle(u)
    for _ in range(12):                         # a pop-up may still be up when the emulator runs slow
        if u.page() == VAMP and u.lit() == base:
            break
        u.wait(0.25)
    check(u.page() == VAMP, "%s: page %d, not back in Vamp" % (how, u.page()))
    check(u.lit() == base, "%s: Vamp's screen not drawn (%d lit, %d expected)" % (how, u.lit(), base))


def roland_page_and_back(key, page):
    def test(u):
        base = vamp(u)
        u.press(key, after=1.5)
        check(u.page() == page, "%s: page %d, expected %d" % (key, u.page(), page))
        check(u.lit() > 100, "%s: the page is blank" % key)
        u.press("EXIT")
        back_to_vamp(u, base, key + ", EXIT")
    return test


def effect_and_back(u):
    base = vamp(u)
    for key in ("DELAY", "MFX"):
        u.press(key, after=1.0)
        check(u.page() == VAMP and u.lit() != base, "%s: no effect display" % key)
        u.press("EXIT")
        back_to_vamp(u, base, key + ", EXIT")
        u.press(key, after=0.5)                 # off again (Vamp: on its page, a press turns it off)
        settle(u, 1.5)


def bus_fx_toggles(u):
    """Vamp's screen comes back after the display. Each press must switch the bus the effect buttons drive, as on the top screen: the BUS FX
    LED alternates (0x30 in mode 6, then 0), one LED message per press."""
    vamp(u)
    states = []
    for _ in range(4):
        with u.lock:
            u.bmc.clear()
        u.press("BUS FX", after=1.0)
        with u.lock:
            leds = sorted(set(p for p in u.bmc if p.startswith("01") and p[4:6] == "30"))
        check(len(leds) == 1, "BUS FX: %s (one LED state per press expected)" % leds)
        states.append(leds[0])
    check(states[0] != states[1] and states[0] == states[2] and states[1] == states[3],
          "BUS FX doesn't alternate: %s" % states)
    u.wait(4.5)                                 # the BUS FX display goes after 3.5 s (the user saw it blank)
    check(u.page() == VAMP and u.lit() > 300, "after the BUS FX display: Vamp's screen blank (%d lit)" % u.lit())


def del_alone(u):
    base = vamp(u)
    u.key("DEL", True)
    u.wait(0.2)
    u.key("DEL", False)
    u.wait(0.3)
    check(u.page() == VAMP and u.lit() != base, "DEL alone: no LISTENER RESET box (%d lit)" % u.lit())
    back_to_vamp(u, base, "DEL alone, the box gone")


def shift_del(u):
    base = vamp(u)
    u.combo("SHIFT", "DEL", after=0.5)
    back_to_vamp(u, base, "SHIFT + DEL (all cleared)")


def exit_leaves(u):
    vamp(u)
    u.press("EXIT", after=2)
    check(u.page() == TOP, "EXIT: page %d, not the top screen" % u.page())
    u.press("PITCH/SPEED", after=1.5)
    u.press("EXIT", after=1.5)
    check(u.page() == TOP, "after leaving, PITCH/SPEED + EXIT: page %d, not the top screen" % u.page())


def notes(u):
    base = BASE + L["tracks"] + L["track_notes"]
    return [u.u8(base + 24 * i + 21) for i in range(track_n(u))]      # struct vnote: 24 bytes, note at 21


def chromatic_on_vamp(u):
    """SHIFT + pad 4 in Vamp: Roland's Chromatic Mode on Vamp's own page (a C in the corner); a riff
    is then one sample at its pitches. Off again when Vamp ends."""
    base = vamp(u)
    u.key("SHIFT", True)
    u.wait(0.2)
    u.pad("4", after=0.2)
    u.key("SHIFT", False)
    settle(u)
    check(u.page() == VAMP, "SHIFT + pad 4: page %d, not Vamp's" % u.page())
    check(u.lit() != base, "no C on Vamp's page")
    check(u.u8(LIGHTS) == 0x1E, "the pad lights aren't the chromatic page's (mode %d)" % u.u8(LIGHTS))
    u.key("REMAIN", True)                       # REMAIN + wheel: the voices, as on Roland's chromatic page
    u.wait(0.2)
    u.turn(1, after=0.2)
    popup = u.u32(0x805922AC + 8)
    u.key("REMAIN", False)
    check(0 < popup < 0x80000000, "REMAIN + wheel: no voices pop-up (%08x)" % popup)
    settle(u)
    check(u.page() == VAMP, "REMAIN + wheel: page %d" % u.page())
    riff(u, ["1", "2", "3", "2", "5", "2", "3", "2"])
    u.wait(1.5)
    ns = notes(u)
    check(len(ns) >= 8 and all(n != 0xFF for n in ns), "chromatic: the loop's notes are %s" % ns)
    u.combo("SHIFT", "DEL", after=0.5)         # SHIFT + wheel up 2: the same riff 2 semitones up
    settle(u)
    u.key("SHIFT", True)
    u.wait(0.2)
    u.turn(1, after=0.2)
    u.turn(1, after=0.4)
    shown = u.screen()
    u.key("SHIFT", False)
    settle(u)
    check(u.page() == VAMP, "SHIFT + wheel: page %d" % u.page())
    riff(u, ["1", "2", "3", "2", "5", "2", "3", "2"])
    u.wait(1.5)
    up = notes(u)
    check(len(up) == len(ns) and all(b - a == 2 for a, b in zip(ns, up)),
          "SHIFT + wheel up twice: notes %s, before %s (2 semitones up expected)" % (up, ns))
    check(any("#" in r for r in shown[20:44]), "SHIFT + wheel: no TRANSPOSE box")
    check(any("#" in r[18:110] for r in shown[24:37]), "SHIFT + wheel: the TRANSPOSE box is empty")
    u.press("EXIT", after=2)                    # the user: EXIT leaves chromatic first
    check(u.page() == VAMP, "EXIT in chromatic: page %d, not Vamp's" % u.page())
    check(u.u8(LIGHTS) == 1, "EXIT in chromatic: pad lights still chromatic (mode %d)" % u.u8(LIGHTS))
    u.press("EXIT", after=2)
    check(u.page() == TOP, "EXIT: page %d" % u.page())
    u.combo("B/G", "C/H", after=3)
    riff(u, ["1", "2", "3", "2", "5", "2", "3", "2"])
    u.wait(1.5)
    ns = notes(u)
    check(len(ns) >= 8 and all(n == 0xFF for n in ns), "chromatic stayed on after Vamp: notes %s" % ns)


def loop_forms(u):
    vamp(u)
    check(vamp_u8(u, "looping") == 0, "a loop before anything was played")
    riff(u, ["1", "2", "3", "2", "5", "2", "3", "2"])
    u.wait(1.5)
    check(vamp_u8(u, "looping") == 1, "a riff played twice: no loop")
    n = track_n(u)
    check(n >= 8, "the loop has %d notes, 8 expected" % n)
    clock = u.u32(BASE + L["clock"])
    u.press("START/END", after=1.0)
    u.press("EXIT", after=1.0)
    check(u.page() == VAMP, "START/END, EXIT: page %d" % u.page())
    check(vamp_u8(u, "looping") == 1 and track_n(u) == n, "the loop changed over START/END")
    check(u.u32(BASE + L["clock"]) != clock, "Vamp's clock stopped")


def roland_off(u):
    """Roland's sampling, copy and pattern select are off in Vamp (the user): no page opens."""
    base = vamp(u)
    for key in ("PATTERN SELECT",):
        u.press(key, after=1.0)
        check(u.page() == VAMP, "%s: page %d opened" % (key, u.page()))
    for key in ("REC", "COPY", "PATTERN SELECT"):
        u.combo("SHIFT", key, after=1.0)
        check(u.page() == VAMP, "SHIFT + %s: page %d opened" % (key, u.page()))
    back_to_vamp(u, base, "after the blocked keys")


def pause(u):
    """SHIFT + HOLD ("PAUSE" on the panel) stops Vamp's loop where it is; again, it goes on from there."""
    vamp(u)
    riff(u, ["1", "2", "3", "2", "5", "2", "3", "2"])
    u.wait(1.5)
    check(vamp_u8(u, "looping") == 1, "no loop to pause")
    n = track_n(u)
    t0 = u.u32(BASE + L["tracks"] + L["track_t0"])
    u.combo("SHIFT", "HOLD", after=0.5)
    check(u.page() == VAMP, "SHIFT + HOLD: page %d, not Vamp's" % u.page())
    check(vamp_u8(u, "paused") == 1, "SHIFT + HOLD didn't pause")
    u.wait(2.5)                                 # the pop-up gone
    check(any("#" in r[90:] for r in u.screen()[56:64]), "no PAUSED on the screen")
    u.pad("4")                                  # played while paused: not recorded
    u.combo("SHIFT", "HOLD", after=0.5)
    check(vamp_u8(u, "paused") == 0, "SHIFT + HOLD again didn't go on")
    t1 = u.u32(BASE + L["tracks"] + L["track_t0"])
    check(t1 != t0, "the loop's beat 1 didn't move over the pause")
    check(vamp_u8(u, "looping") == 1 and track_n(u) == n, "the loop changed over the pause (%d notes, %d before)" % (track_n(u), n))


def off_on_side_trips(u):
    """Pattern select and copy are off on Roland's pages too while Vamp runs (the explorer reached
    them); REC on RESAMPLE's page still starts sampling; after Vamp, PATTERN SELECT works again."""
    vamp(u)
    u.combo("SHIFT", "PITCH/SPEED", after=1.5)
    side = u.page()
    check(side != VAMP, "SHIFT + PITCH/SPEED: no page")
    u.press("PATTERN SELECT", after=1.5)
    check(u.page() == side, "PATTERN SELECT from page %d: page %d" % (side, u.page()))
    u.press("EXIT", after=2)
    u.press("RESAMPLE", after=1.5)
    u.press("COPY", after=1.5)
    check(u.page() == 14, "COPY on RESAMPLE's page: page %d" % u.page())
    u.press("REC", after=1.5)
    check(u.page() == 13, "REC on RESAMPLE's page: page %d, not sampling (13)" % u.page())
    for _ in range(3):
        if u.page() == VAMP:
            break
        u.press("EXIT", after=2)
    check(u.page() == VAMP, "not back in Vamp: page %d" % u.page())
    u.press("EXIT", after=2)
    u.press("PATTERN SELECT", after=1.5)
    check(u.page() == 17, "after Vamp, PATTERN SELECT: page %d" % u.page())


def chromatic_scale(u):
    """In Vamp's chromatic: VALUE press (ENTER) steps the scale, ROLL + wheel the root, as on
    Roland's chromatic page; Vamp's page stays."""
    SCALE, ROOT = 0x82E00AE8, 0x82E00AEC        # g_param_store's cached SCALE and root
    vamp(u)
    u.key("SHIFT", True)
    u.wait(0.2)
    u.pad("4", after=0.2)
    u.key("SHIFT", False)
    settle(u)
    check(u.u32(SCALE) == 0, "scale %d before ENTER" % u.u32(SCALE))
    u.press("VALUE", after=1.0)                 # (the lights: with scale-pads, Major lights the pads
    check(u.u32(SCALE) == 1, "ENTER in chromatic: scale %d, not Major" % u.u32(SCALE))  # as Chrom, stock too)
    root = u.u32(ROOT)
    u.key("ROLL", True)
    u.wait(0.2)
    u.turn(1, after=0.4)
    u.key("ROLL", False)
    check(u.u32(ROOT) == (root + 1) % 12 or u.u32(ROOT) == root + 1,
          "ROLL + wheel: root %d, was %d" % (u.u32(ROOT), root))
    settle(u)
    check(u.page() == VAMP, "page %d, not Vamp's" % u.page())


def rec_setting(u):
    """REC is SINGLE / CHORD / OFF on CTRL 2 (the user, 2026-12-19); OFF: a riff makes no loop."""
    vamp(u)
    u.knob("CTRL 2", 4095)                      # the knob takes over only once it has moved;
    u.knob("CTRL 2", 2048)                      # the reading is inverted: 4095 = fully left
    u.wait(0.5)
    check(vamp_u8(u, "chords") == 1 and vamp_u8(u, "recording") == 1,
          "CTRL 2 middle: chords %d recording %d, not CHORD" % (vamp_u8(u, "chords"), vamp_u8(u, "recording")))
    u.knob("CTRL 2", 0)
    u.wait(0.5)
    check(vamp_u8(u, "recording") == 0, "CTRL 2 right: still recording")
    riff(u, ["1", "2", "3", "2", "5", "2", "3", "2"])
    u.wait(1.5)
    check(vamp_u8(u, "looping") == 0, "REC OFF: the riff made a loop")
    u.press("REC", after=1.0)
    check(u.page() == VAMP and vamp_u8(u, "recording") == 0, "REC: page %d, recording %d (REC is free now)"
          % (u.page(), vamp_u8(u, "recording")))
    u.knob("CTRL 2", 4095)
    u.wait(0.5)
    check(vamp_u8(u, "recording") == 1 and vamp_u8(u, "chords") == 0, "CTRL 2 left: not SINGLE")


TESTS = {
    "rec_setting": rec_setting,
    "chromatic_scale": chromatic_scale,
    "side_trips_off": off_on_side_trips,
    "pause": pause,
    "roland_off": roland_off,
    "loop": loop_forms,
    "pitch_speed": roland_page_and_back("PITCH/SPEED", 4),
    "start_end": roland_page_and_back("START/END", 5),
    "resample": roland_page_and_back("RESAMPLE", 14),
    "effects": effect_and_back,
    "bus_fx": bus_fx_toggles,
    "del_alone": del_alone,
    "shift_del": shift_del,
    "exit": exit_leaves,
    "chromatic": chromatic_on_vamp,
}


def run(image, name):
    t = time.time()
    try:
        with Unit(image) as u:
            TESTS[name](u)
        return name, None, time.time() - t
    except Fail as e:
        return name, str(e), time.time() - t
    except Exception:
        return name, traceback.format_exc(limit=3), time.time() - t


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("image", nargs="?")
    ap.add_argument("--only", default="")
    a = ap.parse_args()
    image = a.image
    if not image:
        image = os.path.join(tempfile.mkdtemp(), "SP404MKII_APP1.bin")
        subprocess.run([sys.executable, os.path.join(REPO, "app1/tools/make_image.py"), "--only", PATCHES, image],
                       check=True, stdout=subprocess.DEVNULL)
    names = [n for n in a.only.split(",") if n] or list(TESTS)
    failed = 0
    with ThreadPoolExecutor(len(names)) as ex:
        for name, err, secs in ex.map(lambda n: run(image, n), names):
            print("%-12s %s (%.0f s)" % (name, "ok" if not err else "FAIL: " + err, secs), flush=True)
            failed += err is not None
    print("%d FAILED" % failed if failed else "all passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
