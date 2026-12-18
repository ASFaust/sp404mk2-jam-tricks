# Backlog

The work queue, in order. Work goes top to bottom, one item at a time: build it, test it on the PC,
commit, then mark it here and start the next. Details live in the topic notes; this file says
what is next and where each thing stands. "PC" means tested offline only; nothing counts as
tested on the device until the user has tried it.

Started 2026-12-18. Branch `web-resolver`, commits local, not pushed.

## Now: Vamp, round 2

The user's list from 2026-12-18 ([vamp.md](topics/vamp.md), "Next, round 2", has the details).

1. **DEL as a held button, START/END resets the listener.** *In progress.*
   - Done: key codes found in Roland's key name table (`0x802E7458`): SUB PAD `0x13`,
     START/END `0x17`, MARK `0x19`, RESAMPLE `0x1C`, BUS FX `0x10`, REMAIN `0x24`; page.h fixed
     (GATE/REVERSE had been swapped; commit `8550f43`).
   - Plan: DEL + BANK clears that track (`cmd_clear` = 1 + track); DEL + SHIFT and SHIFT + DEL
     clear all; DEL alone does nothing. DEL + pad deletes that pad's notes (on the chromatic page:
     that note) from the active track, one undo step each: on Vamp's page through a mailbox (the
     pad doesn't sound); on the chromatic page in `vamp_capture` (SMPL_TASK), where the pad still
     sounds. START/END: `forget_asked`, the engine's `forget()` (heard notes, plan, found). Same
     keys on the chromatic page through `vamp_chrom_key`.
   - Device: does Roland's chromatic page do anything with DEL + pad?
2. **Knobs per track state.** Empty track: CTRL 1 hint, CTRL 2 grid, CTRL 3 strength, VALUE
   wheel record mode. Track with notes: CTRL 1 swing, CTRL 2 grid, CTRL 3 strength, wheel selects
   a part. Swing, grid and strength per track. Grid values from Roland's quantize list (REC
   SETTING page; to find in the firmware). Drops the SHIFT knob page.
3. **Bar counter on the chromatic page**: current bar / total bars.
4. **CHANGE LENGTH** in the sequence edit menu: a number of bars, chosen with the wheel.
5. **Third record mode: SUB PAD rests** (working name), besides TWICE and ONCE.
6. **Recording over a running beat**: free of its meter, only aligned; a new track uses the same
   three record modes. Replaces "PLAY INTO IT".

## Next: Plus note cache ("Plus light")

Design: [time-stretch.md](topics/time-stretch.md), "Note cache and Plus light".

Where it stands (2026-12-18):
- **Done: 3 MB of audio RAM** (commit `234545d`). `AUDIO_RAM` = `0x83CC0000`..`0x83FC0000`
  (`ram.h`). A patch flagged `audio_ram` in `make_image.py` moves the skip-back buffer's end
  down to it (7 movw/movt sites, `SKIPBACK_END_SITES`); the web resolver does the same for other
  releases (`skipbackChanges(…, r.audio_ram)`) and refuses below 2.5 MB. Machine code checked:
  every user computes from end − start, the 7.25 float only scales skip-back time
  ([payload-ram.md](topics/payload-ram.md), "Audio RAM"). Tested with the flag set on
  `vari4-stretch`: v5.52 build, 143 web combinations, resolver equals listed on v5.52, v4.07 and
  v5.00 resolve. **No patch sets the flag yet**: it goes on `vari4-stretch` together with the cache.
- **Not started: the cache code.** Steps, in order:
  1. Host harness: run `tsx_run` on the PC over a fake Roland ring (`app1/proto/stretch/tsx_c.py`
     builds tsx for the host) and record what each call reports (output, read advance, `pos_out`).
  2. Cache core in C (new `tcache.c`): blocks of 2,048 frames in AUDIO_RAM, per block the
     TsxState snapshot at its start and the read/source positions every 64 frames, LRU levels,
     key = pad, sample record (START/end/LOOP), play mode, loop, level `rate_q14`, time ratio,
     channels, hash of the first input frames.
  3. Replay: report the recorded read advance; at a missing block, restore the snapshot with
     `base` remapped to this voice's ring and extend the level. PC test: half cached + half live
     equals all live, bit for bit.
  4. Plus light: nearest level on a grid (setting; 1 = exact cache), output resampled at
     q = 2^((note − level)/12). First play of a level renders it at the level's pitch.
  5. Hook into `tsx_resampler_stereo/mono`, set `audio_ram` on `vari4-stretch`, docs, web
     rebuild. Device: CPU meter with 8+ chromatic Plus notes.
- Open: the envelope correction for Plus light (the user's idea); the voice object offsets used for
  the key are from sample-loop.md and not checked in this release's code yet.

## Later

- Vamp borrows the whole 7.25 MB while it is open (needs Roland's skip-back writer paused and
  reset on the way out; not researched).
- BANK LEDs for tracks; redo; tracks on the chromatic page.
- Review finding 6 from 2026-12-18: an edit and an undo in the same engine tick run in a fixed
  order (edit first).

## Waiting for the device

Everything from 2026-12-17/18 night and since, tested on the PC only:
- Vamp: undo, swing, the sample mode row (names now from Roland's table), sequence edit (wheel
  direction, keys or encoder), tracks, the screen saver.
- The payload range of 256 KB at `0x83FC0000` (projects load, skip-back, looper).
- Once the cache lands: skip-back and the looper with 4.52 MB.
