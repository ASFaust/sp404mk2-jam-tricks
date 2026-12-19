# Testing in an emulator (dm-404)

## Summary

[dm-404](https://github.com/nickpetty/dm-404) (nickpetty) runs Roland's own APP1 v5.52 on an emulated
i.MX RT1060 in a QEMU fork: keys, pads, knobs, the OLED, LEDs, audio, SD and eMMC. It boots our
patched `SP404MKII_APP1.bin` as it is (the payload sits in the flash image after APP1), so a test can
press keys and check what Roland's UI does with our patches, without the device. Built here
2026-12-18; it found three Vamp bugs on its first evening (below).

Our side is `app1/emu/`:
- `emu.py`: `Unit(image)` starts `qemu-system-arm -M sp404mk2`, talks to dm-404's frontend link
  (keys, pads, knobs in; the OLED out) and to QEMU's QMP monitor, which reads guest memory while the
  unit runs (`memsave`), e.g. the current page id at `0x80245880`. `boot()` waits for the top screen
  (about 45 s).
- `test_vamp_pages.py`: Vamp's page tests (Roland's pages from Vamp come back to it, the screen is
  never left blank, BUS FX toggles). Each test boots its own unit; all run in parallel (~65 s).
- `vamp_layout.py`: offsets in Vamp's state, compiled with arm-none-eabi-gcc at test time, so tests
  can read `looping`, the tracks' notes, the clock.
- `fuzz_vamp.py`: random steps (keys, SHIFT/DEL held through several presses and let go in any
  order, pads, wheel, knobs) with a loop running; after each, the rules of Vamp as a mode
  (vamp-pages.md). A failure prints the seed and the last steps; `--seeds N --trace` replays it.
  On the build before the pass-through it fails 2 of 8 seeds.
- `explore_vamp.py`: breadth-first over Vamp's screens: every key, SHIFT + key and wheel detent from
  every screen found, the same rules; writes the measured state machine as JSON.
- `probe_keys.py`: every panel key, on the top screen and in Vamp: which page it opens, where EXIT
  goes (the measured table in [vamp-pages.md](vamp-pages.md)).
- `panel_keys.json`, `panel_analog.json`: the key matrix and analog channels, from dm-404's
  `frontend/panel.json`. SHIFT comes from the BMC (packet `00ffff01` / `00ffff00`).

Run: `SP404_QEMU=.../qemu-system-arm SP404_EMMC=.../emmc.img python app1/emu/test_vamp_pages.py`
(builds the image with `make_image.py --only no-efx-timeout,scale-pads,chrom-voices,vamp` unless
one is given).

## Building it on this machine (Ubuntu 20.04)

dm-404 is built for Windows; QEMU itself builds on Linux. What this machine needed:

1. **glib ≥ 2.66** (QEMU 11.1.2's minimum; Ubuntu 20.04 has 2.64 and no headers): glib 2.80.5 from
   source with meson, its own libffi and pcre2 subprojects, installed into a local prefix.
2. **A Python venv** (3.9, from `/shared/work/venv`) with `meson`, `ninja`, `pkgconf`, `packaging`,
   `tomli`.
3. **QEMU v11.1.2** with dm-404's `core/qemu/patches/*.patch` applied and `core/qemu/hw`, `include`
   copied over (what dm-404's `tools/qemu_sync.sh` does), plus `app1/emu/qemu-local.patch`:
   QEMU's compiler gate (GCC ≥ 10.4) lowered to a warning, since this machine has GCC 9.4 and it
   compiles fine; and `libdl` for dm-404's effects loader (glibc < 2.34).
4. Configure: `configure --python=VENV/bin/python --target-list=arm-softmmu --disable-docs
   --disable-werror --disable-tools --disable-guest-agent --disable-sdl --disable-gtk --disable-vnc
   --disable-pixman --enable-debug-info --extra-ldflags=-Wl,-rpath,PREFIX/lib` with
   `PKG_CONFIG_PATH=PREFIX/lib/pkgconfig`; `ninja qemu-system-arm`.
5. A blank internal drive: dm-404's `tools/fatimg.cpp` (builds with g++ `-std=c++2a`),
   `fatimg create emmc.img 16384 exfat bare SP-404MKII` (sparse, 2 MB on disk). Tests open it with
   `snapshot=on`; the unit's flash is a fresh erased file per test.

No effects engine (dm-404's `sp404fx` library): the mix stays dry, which UI tests don't need.

State 2026-12-18: everything is in the session scratchpad (`/tmp/claude-0/s/555503039693/
scratchpad/ext`: `build-qemu/qemu-system-arm`, `dm-404/build/emmc.img`), which a reboot clears.
To keep it, move it somewhere durable (needs the user's OK for where).

## What it can't tell

- Sound: the effects chip's program is encrypted; dm-404 has a stand-in we don't load. Timing and
  CPU load are not the device's (the CPU meter, the time-stretch cache's speed need the device).
- Pads are analog readings (4095 at rest; a sample plays at its level from 100 down); feel and
  velocity curves are approximations.
- Boot is ~45 s per unit, so each test costs a boot; they run in parallel (the machine has 256
  cores).

**Time in the emulator is not wall-clock time.** The firmware's clock follows the emulated CPU
(DWT cycle counter), which runs faster or slower than real time with the host's load: the same
2 s riff gave loops from 35000 to 47000 ticks with 8 units at once. Pad hits from Python must be
held 80 ms (50 ms ones got lost). So tests check what happens, not exact timing; the recognizer's
timing stays with the host tests (`app1/proto/vamp`).

## Found with it (2026-12-18)

1. **Black screen after an effect display in Vamp.** EXIT from DELAY, MFX, ... left Vamp's page
   blank until something changed. Vamp now redraws when the effect display goes.
2. **BUS FX toggled twice per press in Vamp:** Vamp passed both its press and its release to
   `TopScreen_HandleKey`, which toggles on either; the top screen passes only the press
   (`TopScreen_KeyUp`'s list). Fixed by the pass-through, which copies that list.
3. **Blank screen when one of Roland's pop-ups closes over Vamp** (SHIFT + DEL "ALL CLEARED", or the
   "select a pad" pop-up RESAMPLE leaves when you EXIT it). Vamp watched only its own pop-ups; it now
   watches Roland's pop-up timer (`0x805922AC` + 8: ms left, −1 when none) and redraws when any
   pop-up ends.
4. Pages that leave by asking for the top screen (START/END page 5, RESAMPLE 14) lost Vamp: their
   EXIT now comes back to Vamp (`hook_request_page`).

5. **Vamp ended (and page.c kept it requested) when the top screen came by a way that isn't a
   request:** SHIFT + START/END opens page 8; SHIFT + EXIT there goes to the top screen directly.
   Found by the fuzz test; Vamp's page now opens again.

6. **Pattern select, copy and sampling reachable from Roland's pages inside Vamp** (SHIFT +
   PITCH/SPEED, then PATTERN SELECT; RESAMPLE, then COPY): found by the explorer (139 screens, 1316
   transitions at depth 2, 2026-12-19). Pattern select and copy are now off there too.

The tests fail on the build from before these fixes (5 of 9) and pass after. Since then a 10th:
`loop` (a riff played twice on the pads makes a loop of 8 notes; it keeps running over START/END).
