# Backlog

The work queue, in order. Work goes top to bottom, one item at a time: build it, test it on the PC,
commit, then mark it here and start the next. Details live in the topic notes; this file says
what is next and where each thing stands. "PC" means tested offline only; nothing counts as
tested on the device until the user has tried it.

Started 2026-12-18. Branch `web-resolver`; pushed on request (the website itself loads `main`).

## Now: Vamp, round 2

The user's list from 2026-12-18 ([vamp.md](topics/vamp.md), "Next, round 2", has the details).

1. ~~**DEL as a held button, START/END resets the listener.**~~ Built 2026-12-18, PC tests
   (`test_tracks.py`: DEL + BANK, DEL + pad, undo, START/END mid-riff with its negative control).
   Key codes from Roland's key name table (`8550f43`). Device: Roland's chromatic page with DEL
   held + pad (its own behaviour, if any, still runs); the pad numbering on Vamp's page
   (bank × 16 + pad, as the note capture counts).
2. ~~**Knobs per track state.**~~ Built 2026-12-18, PC tests (`test_grid.py`, `test_swing.py`).
   Grid values found in the firmware: Roland's pattern QTIZE RESO (GRID 32, 16.3, 16, 8.3, 8, 4.3, 4)
   plus AUTO. Swing is a displacement of where quantized notes land; the grid stays straight (the
   user). Lost on purpose: METER correcting a loop that is still the bare riff (CTRL 1 is SWING
   once a track has notes). Device: knob pick-up after a track change.
3. ~~**Bar counter on the chromatic page**~~ Built 2026-12-18, PC preview: the page's title becomes
   `VAMP A  2/4` (track, part playing / parts). Device: the counter moves with the loop (the page's
   tick), nothing of Roland's sits under the title, the effect display still covers it.
4. ~~**CHANGE LENGTH**~~ Built 2026-12-18, PC tests (`test_edit.py`, 6 cases) and preview: menu item
   LENGTH, the wheel sets 1–16 parts. Longer repeats the chain from its start (my choice; empty new
   parts would be the alternative). Device: the menu with five rows over the knob row.
5. ~~**Third record mode: SUB PAD rests**~~ Built 2026-12-18, PC tests (`test_rests.py`, 5 cases and
   3 controls), shown as ONCE + RESTS. The riff ends at the first bar line with nothing on it; the
   loop starts there without a silent bar (its first notes up to ~0.1 s late, once). Device: SUB PAD
   reaches Vamp on both pages; how the late first notes feel.
6. ~~**Recording over a running beat**~~ Built 2026-12-18, PC tests (`test_meters.py`: TWICE, 80 ms
   late, ONCE, RESTS, a 4/4 control, undo; `test_tracks.py` reworked: B now plays its riff twice). Each
   track has its own length, meter, grid and start; the tempo is shared and set by the first loop. A
   new track starts on a beat of the running loop. Device: a 3/4 track over a 4/4 one, by ear.

## Now: Vamp, round 3 (the user, 2026-12-18, after trying d1070dd on the device)

Device: round 2 and the fixes of `903b52b`/`d1070dd` work ("works beautifully"). In my order:

1. ~~**The chromatic page's VAMP x/y**~~ Built 2026-12-18, PC preview: two small lines at the bottom right
   (x 90.., y 49..; `VAMP A` over `2/4`), Roland's title row (with the scale) stays. Device: nothing of
   Roland's in that corner.
2. ~~**BUS FX**~~ and 3. ~~**REMAIN + pad**~~ Built 2026-12-18 (build only): Vamp's page took every key it
   didn't use; both keys now go to `TopScreen_HandleKey`, down and up, as on the top screen. Device: BUS FX,
   SHIFT + BUS FX (its page, and back), REMAIN + pad.
4. ~~**BANK lights**~~ Built 2026-12-18 (build only): `BankLights` (`0x8002A7C8`, runs on redraw flag bit 3)
   hooked at its entry; after Roland's values, Vamp's page sets the five through `Key_Light` (`0x800D4910`):
   selected track full, others with notes half (`0x60`), muted ones mode 2 (Roland's F-J mode, probably
   blinking), empty dim. Device: whether 0x60 shows as half and mode 2 blinks; the lights after leaving.
   Changed 2026-12-18 (the user): only while SHIFT is held (on Vamp's page and the chromatic page); without
   SHIFT they show the sample bank as Roland's do.
5. ~~**Chromatic page in Vamp:**~~ Built 2026-12-18 (build only): the wheel bends (25 cents a detent,
   ±2 semitones, through FINE; glides back 0.3 s after the last detent: a proposal), CTRL 1 scrolls the
   keys (absolute), CTRL 2, 3 nothing; SHIFT/ROLL/REMAIN + wheel stay Roland's. Device: how the bend
   sounds and feels; notes started during a bend; the scroll range with and without scale-pads.
6. **Track B over a running beat**: analysed 2026-12-18 on the PC (`sim_arp.py`; vamp.md, "Track B over
   a running beat"). Sixteenth arps merge neighbours and lose notes, positions drift; the cause is that
   B is still found as if no tempo existed. A direction and four questions for the user are written
   there. **Waiting for the user.**
7. Then the Plus cache (below).

Not wanted now (the user): redo (niche); Vamp borrowing the whole 7.25 MB (the Plus cache may make it
unnecessary). SINGLE with drums comes after track B recording works.

## Next: Plus splice-decision cache

Design: [time-stretch.md](topics/time-stretch.md), "Splice-decision cache". The user's idea
(2026-12-18): cache the splice plan Plus computes, not its output audio. It replaces the audio
cache and Plus light ("Note cache and Plus light", kept there as the first design).

Where it stands (2026-12-18):
- **Done: 3 MB of audio RAM** (commit `234545d`). `AUDIO_RAM` = `0x83CC0000`..`0x83FC0000`
  (`ram.h`). A patch flagged `audio_ram` in `make_image.py` moves the skip-back buffer's end
  down to it (7 movw/movt sites, `SKIPBACK_END_SITES`); the web resolver does the same for other
  releases (`skipbackChanges(…, r.audio_ram)`) and refuses below 2.5 MB. Tested with the flag set on
  `vari4-stretch`: v5.52 build, 143 web combinations, resolver equals listed on v5.52, v4.07 and
  v5.00 resolve. The splice lists need far less than 3 MB;
  `vari4-stretch` takes it now (2026-12-18, the user's earlier go-ahead for the 3 MB buffer).
- **The cache code.** Steps, in order:
  1. ~~Host harness~~ Done 2026-12-18 (`test_tcache.py`, all bit-exact incl. cut lists; time-stretch.md).
  2.-4. ~~`tcache.c`, the hook, the patch flag~~ Built 2026-12-18 (PC tests, build; time-stretch.md):
     8 KB slots in AUDIO_RAM, LRU, key = pad, rate, ratio, channels, hashes of the pad record and the
     first source samples; `vari4-stretch` sets `tcache_on` and `audio_ram`. **Device test next:** CPU
     meter with 8+ chromatic Plus notes (first time, again), same sound, skip-back with 4.5 MB.
- **Emulator check (2026-12-19, `app1/emu/probe_tcache.py`):** a recorded tone on pad 2, VARI Plus.
  The arena is set up on the first Plus note (383 slots); each note takes one slot, repeats hit it
  (same slot, `used` moves on, no new slot), a new PITCH gets its own slot (16 splices at +3), and
  the key's pad reads 1 for pad 2, so the voice offset (`0x14274`) is right. The replayed +3 note equals
  the live one sample for sample up to the release (`cmp_notes.py`). Still open: in two earlier runs
  a first play stopped recording its list after ~0.3 s (end_at 14336 / 12288 of a 1.5 s note) and a
  replay didn't extend it; the run with the state poller recorded whole notes. A mid-note ring reset
  would do it (re-init with an empty ring: `list_for` gives NULL). Harmless (the note goes on live,
  just uncached); worth a reset counter if it shows on the device. CPU saving: device only.

## Now: Vamp, round 4 (2026-12-18, the user)

1. ~~SHIFT knob page~~ Built (preview): CTRL 2 is REC (SINGLE / CHORD); with SHIFT held, CTRL 1 is GRID.
2. ~~Chromatic counter flickers / missing~~ Built (build only): drawn after the page's items, every tick.
3. ~~Record mode order ONCE, TWICE, ONCE + RESTS with small arrows~~ Built (preview).
4. ~~SUB PAD still plays the pad in ONCE + RESTS~~ Built (build only): the type-4 call is hooked too.
5. ~~Penta scroll down to -24~~ Built (layout test).

## Next: Vamp, round 5 (2026-12-18, the user)

Direction (the user): Vamp is a performance mode for the device. From it most of the SP's features
should still be reachable (skip-back, chop, START/END, EXT SOURCE, ...); some get remapped (the
chromatic page, REC); a few must be off because they clash. Approach: add features back one at a
time, each with its key map checked, rather than letting everything through and removing.

1. ~~**Listener reset on DEL:**~~ Built 2026-12-18 (preview): `del_alone`, checked in the panel tick when
   DEL is let go; `toast()` draws the box on Vamp's page. DEL pressed and let go alone (no pad, BANK or SHIFT in between) resets
   the listener. As a small pop-up like chromatic's "POLY x VOICES", not a full-screen message: it's
   the most transient state there is. (Frees START/END for item 2.)
2. ~~**START/END:**~~ Built 2026-12-18 (emulator test `start_end`): pass-through, page 5, EXIT back
   to Vamp. Was: **START/END:** Roland's page for the current sample's start, end and loop point, from Vamp, and
   back to Vamp after it.
3. ~~**EXT SOURCE** works in Vamp~~ through the pass-through (emulator: no page, as on the top
   screen; its sound not checked: no input in the tests).
4. ~~**BUS FX toggles properly**~~ Fixed 2026-12-18 (emulator test `bus_fx`): Vamp passed its release
   too, and Roland's handler toggled back. Was: **BUS FX toggles properly** on Vamp's own page (it does on the chromatic page; on Vamp's page it
   doesn't toggle right).
5. ~~**Chromatic pads on Vamp's own page.**~~ Built 2026-12-19 (emulator test `chromatic`), see
   round 6 item 4. Was: **Chromatic pads on Vamp's own page.** Only inside Vamp: Vamp's screen stays the main screen (the
   user likes its layout, not the stock chromatic one), and the pads can be switched to chromatic
   there, shown by a small "C". To make room, the status says "REC" while recording and nothing when
   not (instead of "REC OFF"). Roland's chromatic screen stays as it is, outside Vamp and in it.
   Vamp's page then works out the pads' pitches itself (from the scale tables inkey.c writes).
   Keys that come with it:
   - REMAIN with chromatic on: change the number of voices with the VALUE wheel.
   - REMAIN + pad with chromatic off: Roland's "remap to the current bus".
6. ~~**Pass-through:**~~ Built 2026-12-18 (emulator-tested): keys Vamp doesn't own go to
   `TopScreen_KeyDown`/`KeyUp` with Vamp's page (a release only if its press went), and pages that
   leave by asking for the top screen come back to Vamp (`hook_request_page`). START/END, RESAMPLE,
   PATTERN SELECT, HOLD, EXT SOURCE, MARK (skip-back), REMAIN, BUS FX, ... now do what they do on the
   top screen. Still Vamp's: DEL, COPY, REC, REC SETTING, BANK, SHIFT + BANK / PATTERN SELECT / DEL,
   EXIT, the effect buttons (its variant), the wheel, VALUE press, the sample mode row.
   Was: **Pass-through:** keys Vamp's page doesn't own go to the top screen's handler (TopScreen_HandleKey),
   as if the top screen showed; the ones that clash are blocked. Pages they open come back to Vamp
   on EXIT (as PITCH/SPEED does). Replaces adding Roland's features one key at a time.
7. ~~**Behaviour tests in an emulator:**~~ Built 2026-12-18: [emulator.md](topics/emulator.md),
   `app1/emu/`. 9 tests, all pass; on the build before tonight's fixes 5 fail. Found: black screen
   after an effect display, BUS FX toggling twice, blank screen when Roland's pop-ups close, pages
   that lost Vamp on EXIT. Was: **Behaviour tests in an emulator:** dm-404 (nickpetty, QEMU fork running APP1 5.52) built on
   Linux, booting our patched image headless; tests press keys over its link, read the page id and
   Vamp's state through QEMU's gdb stub, and grab the OLED. A table of Roland's pages with the edges
   Vamp should have (key -> page, EXIT -> back to Vamp) drives them, and doubles as the list to review
   with the user.
   State 2026-12-18 night: blocked on the build machine. QEMU 11.1.2 needs glib >= 2.66 and its
   headers; this machine (Ubuntu 20.04) has glib 2.64 and no -dev packages (no pkg-config, ffi,
   pcre2, pixman headers). Getting a newer glib (a conda/micromamba env in /opt, or glib's source)
   was not allowed without the user's OK. QEMU source v11.1.2 and dm-404 are cloned in the
   session scratchpad; a Python 3.9 venv with meson/ninja/pkgconf exists there too. Needs from the
   user: an OK to install the build dependencies (apt -dev packages plus a newer glib, or a
   conda env), or a machine where QEMU 11 builds.
   The pages table to review: [vamp-pages.md](topics/vamp-pages.md).
8. **Feature list:** go through the SP's features (skip-back, chop, resample, pattern, effects, MFX,
   DJ, ...) and mark each: works in Vamp / remapped / off because it clashes. Then add them back in
   that order.

## Later

- ~~Tracks on the chromatic page~~ Built 2026-12-18 (build only): SHIFT + BANK selects / mutes there too,
  with the same pop-ups (Roland's SHIFT + BANK there is lost while Vamp runs, as on Vamp's page).
- SINGLE with drums (after track B recording).
- Not wanted now: redo; Vamp borrowing the whole 7.25 MB.
- ~~Review finding 6~~ (an edit and an undo in the same engine tick run edit first): closed 2026-12-18,
  not worth a fix. They come from two presses in the panel task, and the engine looks every ~1.3 ms,
  so both in one tick would need two presses closer together than a hand makes them.

## Waiting for the device

Everything from 2026-12-17/18 night and since, tested on the PC only:
- Vamp: undo, swing, the sample mode row (names now from Roland's table), sequence edit (wheel
  direction, keys or encoder), tracks, the screen saver.
- The payload range of 256 KB at `0x83FC0000` (projects load, skip-back, looper).
- Once the cache lands: skip-back and the looper with 4.52 MB.

## Round 6 (2026-12-18)

1. ~~Roland's sampling, copy and pattern select off in Vamp~~ (REC, COPY, PATTERN SELECT, alone or
   with SHIFT; emulator test `roland_off`).
2. **Vamp is a mode:** its page is home while it runs; Roland's pages are side trips that come back;
   EXIT on Vamp's page is the only way out. Redirect every request for the top screen while Vamp
   runs, not only those from pages opened from Vamp.
3. **Fuzz test in the emulator:** random keys, combos, pads; after each step check the page is
   Vamp's or an allowed one, the screen isn't blank past a pop-up, the loop runs.
4. ~~**Chromatic in Vamp on SHIFT + pad 4**~~ Built 2026-12-19 (emulator test `chromatic`): SHIFT +
   pad 4 on Vamp's page switches Roland's Chromatic Mode (param `0xBF`, which Roland's pad routine
   follows) on and off; Vamp's page stays, with a small C in the corner; Roland's chromatic page
   doesn't open in Vamp any more. The corner says REC while recording, nothing otherwise (was
   REC OFF). REMAIN and REMAIN + wheel set the voices as on the chromatic page (chrom-voices). Vamp
   turns Chromatic Mode off when it ends. Then (the user, 2026-12-19): SHIFT + wheel transposes
   a semitone a click (up = higher; "TRANSPOSE +n"); the pads light as on Roland's chromatic page
   (pick `0x32`, the lights' mode, = `0x1E`; found by diffing the pick store in the emulator; the
   96 LED messages match the stock page's); EXIT leaves chromatic first, then Vamp.
7. ~~**Pattern select and copy off on Roland's pages too**~~ while Vamp runs (the explorer reached
   them from SHIFT + PITCH/SPEED and RESAMPLE): `hook_ui_message` on `UI_DispatchMessage`. REC and
   DEL stay (REC on RESAMPLE's page starts resampling). Emulator test `side_trips_off`.
5. ~~**Pause**~~ on SHIFT + HOLD, as printed (the user): built 2026-12-18, emulator test `pause`.
   Stops in place and goes on from there (every track's beat 1 moves by the pause). Mute needs no
   building: Roland's bus mute silences Vamp's notes and the loop keeps time.
6. **Tape looper** (the user, 2026-12-18): record the input into a loop in sync with Vamp, Vamp as a
   hybrid tape and pattern looper. Big; research first (memory, playback path). Feasible in
   principle: APP1 receives either the mix or the input alone (ROUTING), as skip-back and the
   sampler do (audio-routing.md); limits: one source at a time, memory, feedback with Mix.
8. ~~**REC on the REC setting**~~ (the user, 2026-12-19): SINGLE / CHORD / OFF on CTRL 2 and REC
   SETTING; the REC button is free (does nothing in Vamp), the corner shows only PAUSED and C.
   Emulator test `rec_setting`.
9. ~~**Scale and root in Vamp's chromatic**~~ (the user: ENTER): VALUE press cycles SCALE, ROLL +
   wheel the root, as on Roland's chromatic page; the scale-pads layout follows every tick.
   Emulator test `chromatic_scale`.
10. ~~**Blank screen after the BUS FX display**~~ (the user saw it): it's an item on the page
   (`0x805925A0`), not a pop-up; Vamp redraws when it goes. In test `bus_fx`.
11. ~~**The chromatic key in the corner**~~ (the user, 2026-12-19): CHROM, or root and scale (D MIN,
   F# PENT MAJ) in the small font, where REC was.
12. ~~**LENGTH is a bar's beats**~~ (the user, 2026-12-19: a bar is one letter, a beat one beat in
   it, LENGTH changes the bar's meter). Only the selected bar, like REVERSE: if its letter is
   shared it gets one of its own (or that of a bar it now equals: same notes and beats). Shorter
   hides the notes past the new end (kept, back when it is longer again); longer adds empty beats.
   The old LENGTH (number of bars) is gone: DUPLICATE, DELETE and x2 do that. PC tests
   `test_edit.py` (absolute times, bars of different lengths).
13. ~~**PHASE**~~ (the user's "phase shift" / roll): the selected bar's notes a grid step later or
   earlier per wheel click, round the bar; a press or EXIT ends it. Named PHASE, not ROLL (Roland's
   ROLL button). PC tests `test_edit.py`.
14. ~~**Empty TRANSPOSE pop-up**~~ (the user saw it): `toast()` kept a pointer to `offset_tick`'s
   stack text; it copies the text now (`V->toast_text`). Emulator: the old build shows an empty box,
   the new one TRANSPOSE +2; test `chromatic` looks inside the box now.
