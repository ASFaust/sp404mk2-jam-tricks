# Vamp: a pattern-recognizing note looper for chromatic mode

Working title. A *vamp* is a short passage repeated until the player moves on. Alternatives:
Riff Catcher, Ostinato, Riff Loop.

## Summary

**2026-12-18, overnight, tested on the PC only:** screen saver, undo, swing, the sample mode row, sequence edit and
tracks; see "Next".

**State (2026-12-17): the looper runs on the PC (steps 1-2). Its first version for the SP works on the
device: beats or riffs, the screen, knobs, ONCE, effects and PITCH/SPEED were all used while jamming. Practice
(REC off on an empty track) is built but only tested on the PC. What comes next: "Next" below.**

Play a riff a few times in chromatic mode. The SP recognizes the repeating part and its BPM,
then loops it, so you can play over it and add layers. It loops **notes**, not audio, so it
doesn't need the audio routing that blocks the [audio looper](looper.md), and a loop can be
quantized, edited and saved as a pattern.

**What Vamp is for** (the user, after the second device test, 2026-12-17): "we smoothed the one step that
always really bothered me: get the first loop going, after that just layer layer layer. That first loop is
really what vamp does for you. The rest is kind of just a sequencer built on top of that." So the start has
to stay this simple, and settings that only matter there don't belong on the screen later.

First goal: **one track, with good pattern and BPM recognition.** The rest builds on that.

## The idea (from the user)

- In chromatic mode with an instrument, press REC: a new page opens. Play a pattern.
- Repetition is detected in the notes played, which gives the loop and the BPM.
- The BANK buttons are tracks. The first pattern sets the BPM and goes into A/F; then play over
  it to record the next. BANK buttons mute and unmute. Their LEDs show unused, playing, muted,
  recording (recording perhaps on the REC light instead).
- If a pattern is already playing on entry, it sets the BPM.
- EXIT asks "Save to pattern?" and saves all unmuted tracks together into a slot, chosen as
  elsewhere on the SP (free slots blink, BANK buttons pick the bank).
- Quantization: align the detected pattern to the beat.

Later:
- Change instrument between tracks (bass line first, then a lead).
- Tracks of different lengths, for constantly shifting combinations.
- Variations: play a different note every second pass, and the track becomes a pattern twice as
  long with that change. (Now done with ×2, see "The loop: three rules".) Needs a polyphony setting per track, so a new note replaces an old one.

## Controls on the SP

From the user (2026-12-17), after playing with the PC version. What is built so far: "The looper on the SP".
This replaces what the idea above says about REC, EXIT and the BANK buttons. Key `live.py` uses today in
the last column.

| Control | In Vamp | Decided | PC |
|---|---|---|---|
| BANK B + BANK C | Enter Vamp, from the normal screen, so a loop can also start with a beat. Like the [tuner](tuner.md) on A + B | yes | |
| EXIT | "Save to pattern?"; EXIT again leaves without saving | yes | `q` |
| REC | Nothing since 2026-12-19 (the user): REC on/off is OFF on the REC setting (CTRL 2, REC SETTING); Roland's sampling stays off | no | |
| DEL (held) + BANK A–E | Clear that track (built 2026-12-18, see "Tracks") | yes | Enter: selected track |
| DEL + SHIFT, SHIFT + DEL | Clear all tracks and the tempo | yes | |
| DEL + pad | Delete that pad's notes (on the chromatic page: that note) from the selected track | yes | |
| DEL alone (pressed and let go, nothing with it) | Reset the listener: forget what it heard, the loop stays. A small box over Vamp's page for 1 s (Roland's pop-up on the chromatic page). Round 5, the user: was START/END | yes | |
| START/END | Nothing yet (round 5: to become Roland's START/END page) | yes | |
| COPY | x2 | yes | `x` |
| SHIFT + PATTERN SELECT | Undo (printed on the device); built, see "Undo" | yes | none |
| SHIFT + HOLD | Pause (printed on the device): the loop stops where it is, its notes go off, the page shows PAUSED; again, it goes on from that spot. Pads still play while paused, nothing is recorded. Built 2026-12-18, emulator-tested | yes | VAMP: PAUSE / PLAY |
| REC SETTING | SINGLE → CHORD → OFF (OFF: rehearsal, nothing is recorded into the loop) | yes | `c` |
| CTRL 1 | Empty track: hint AUTO, 4/4, 3/4. With notes: SWING of the selected track (built, see "Swing") | yes | `m` |
| CTRL 2 | REC: SINGLE / CHORD / OFF, as REC SETTING (round 4; OFF since 2026-12-19, the user's wish). The screen's corner no longer says REC | yes | |
| SHIFT + CTRL 1 | GRID of the selected track: AUTO, 4, 4.3, 8, 8.3, 16, 16.3, 32 (the second knob page, shown while SHIFT is held) | yes | |
| CTRL 3 | QUANT (strength) of the selected track | yes | `--quantize` |
| VALUE wheel on an empty track | Record mode, in this order: ONCE, TWICE, ONCE + RESTS; small arrows at the edges show where it can go | yes | `o` |
| SUB PAD | In ONCE + RESTS while listening: a rest (heard for the timing, never played). Round 4 fix: in normal play SUB PAD comes as event type 4, pad 0xA0, through a second `Pad_PlayCurrent` call (`0x80050CBC`), now hooked too | yes | |
| Effect buttons | Effect off: turns it on and opens its page. On: opens its page. On its page: turns it off | yes | |
| SHIFT + 4, EXIT | Into chromatic and back to Vamp, without the save question | yes | |
| SHIFT + BANK | Select track (replaces BANK VOLUME in Vamp); on the selected one: mute. Built, see "Tracks" | yes | |
| VALUE wheel, VALUE press | Sequence edit: select a part, its menu (built, see "Sequence edit") | yes | |
| SHIFT + VALUE wheel | Loop one beat longer / shorter | not in the first version | |
| Screen | The chain (A A B B) of the selected track | yes | last line |

Clashes with Roland's functions (shortcut list for v4.00, and [looper.md](looper.md)):
- SHIFT + REC was the first choice for entering. It is TR-REC while a pattern plays, so the user moved
  Vamp to BANK B + BANK C. The first of the two keys switches the bank; put it back, as the tuner does.
  B now belongs to both pairs, so saving the bank has to be shared with the tuner's hook.
- **The CTRL knobs control the effects only while the effect's page is open**; otherwise they belong to
  Vamp, with SHIFT for a second set. So an effect takes two presses to turn off from the Vamp page.
  EXIT goes back to Vamp with the effect on, without the save question. In Vamp only.
- BANK VOLUME, SOUND GENERATOR (SHIFT + REC SETTING) and BANK PROTECT (SHIFT + COPY) aren't reachable
  in Vamp, or have to be passed on.

**Pads and chromatic inside Vamp** don't have to be rebuilt; Roland's own code can be called, see "Pads,
and moving on to other pages" in [custom-pages.md](custom-pages.md). Consequences for the design:
- The looper runs apart from its page, so that the loop goes on while another page is open.
- In chromatic, Roland's page gets the keys. REC, DEL, COPY and undo have to be caught there while
  Vamp runs (`hook_chrom_on_key` already sits in front of that page), and the chain needs a spot on it.

**First test version** (2026-12-17, patch `vamp`, `app1/payload/vamp.c` and `combo.c`): only the page, no
looper. BANK B + BANK C opens it with a start screen (drawn by `app1/tools/vamp_splash.py`); pads and BANK
buttons work, SHIFT + 4 opens chromatic, EXIT there comes back. The page shows the code of the last button.
Tested on the device: it opens and the bank stays the same, SHIFT + 4 opens chromatic, EXIT works, and the
tuner still opens on A + B. Button codes read off the page (hex): COPY 23, DEL 1A, REC 1B, PATTERN SELECT 14,
PATTERN EDIT 15, REC SETTING 16, effect buttons 2B to 30.

The start screen is animated since then (2 s, anything you touch skips it): the jaw slams down, the letters
appear, two drops fall, the bite drops away from the page. On the device it looks great
but runs at an uneven speed, see "Clocks" below.

### The looper on the SP

Patch `vamp`. `vamp_engine.c` and `vamp_find.c` are `engine.py` and `detect.py` in C; `vamp_state.h` holds
the state, `vamp.c` ties them into the firmware. The first version (TWICE only, no knobs) works on the
device; then beats, the new screen, the knobs, effects and PITCH/SPEED.
REC off on an empty track is only tested on the PC.

| Part | Where it runs | Hook |
|---|---|---|
| Clock, 32 units of 1/24000 s per call | audio interrupt, every 64 frames | `SeqClock_Tick` `0x80004F70` → `hook_seq_clock`; wakes SMPL_TASK every 2.67 ms (bit `0x20`) |
| Catch notes | SMPL_TASK | `0x800BD5A0` → `hook_note_capture` |
| Loop and playback | SMPL_TASK, after Roland's handler | vtable word `0x8022D264` → `hook_smpl_event`; plays through `0x80067A68` like a pattern: type 0 pad, `0x14` chromatic |
| Recognition | panel task, so that it can't hold up the audio | `hook_panel_event` |
| DEL, COPY, REC on the chromatic page | panel task | `hook_chrom_on_key`, with a pop-up |
| Bar counter on the chromatic page | panel task | `hook_chrom_draw/update/tick` (slots `0xC8`/`0xCC`/`0xD0`) → `vamp_chrom_title` |

- Play a riff twice, play over it; DEL clears, COPY is x2, REC off/on. Pads and chromatic notes can be mixed.
- CTRL 1 RIFF (ONCE, TWICE), CTRL 2 METER (AUTO, 4/4, 3/4; only for ONCE), CTRL 3
  QUANT (0-100 %, changes the running loop too, because the raw timing is kept). They work at once, like
  `sample-knobs`, with the same protection against pot jitter. The settings stay until power-off.
- RIFF and METER are there only on an empty track, after the user's feedback. With a loop, those
  knobs do nothing and their names are gone, so they are free for something else. One exception: right
  after ONCE, METER stays until something is played over the loop, since it can still correct the guess.
- REC also works on an empty track (the user: "the purpose is practice"): off, nothing is heard and no
  loop can start, and a ONCE countdown is cancelled; the screen says REC OFF. On again, it listens from there.
  DEL always turns it on.
- **Effect buttons** and **PITCH/SPEED**, see below.
- REC SETTING switches SINGLE / CHORD (pop-up). SINGLE replaces only chromatic notes of the same
  sample; ordinary pads always join.
- **Screen**, after the user's feedback: no bank and no button hints. On top the three settings in the
  order of the knobs, below them the parts as large letters, the one that plays underlined, a line for the
  position, small the BPM, and REC OFF only when it's off. While listening it shows PLAY IT ONCE / TWICE and
  a tick for every hit it heard in the last 8 s; in ONCE then the beats until the loop starts (IN 3).
  `tools/spfont.py` reads Roland's fonts from the firmware, for true previews on the PC.
- EXIT stops and forgets the loop, without a question for now. So does reaching the main screen.
- Up to 16 passes and 448 notes. A note keeps its velocity.
- Not yet: the second page of knobs, saving, tracks, the sequencer's tempo. Undo: below, not yet on the device.
- Tests: `app1/proto/vamp/test_c.py` compares the C code with the Python code (934 of 935 riffs and beats
  give the same loop, one has an extra note) and runs `test_engine.py` on it, ONCE included.

**Effects.** Roland's effect display isn't a page but an item (`XITEM_EFXEDIT`) that `EfxEdit_OpenOn`
(`0x800BD800`) puts on the page that is open. `EfxButton` (`0x80134218`) takes the buttons only on a fixed list
of pages: chromatic (`0x18`) is on it, our 93 isn't, so they did nothing on Vamp's page. `vamp.c` sets the
current page to `0x18` for the length of that call. `page.c` draws nothing while the display is open, and the
knobs go to `Knob_ToEffect`. A lit button whose display is closed only opens it, the user's rule; Roland
would turn the effect off. On the chromatic page Roland's own behaviour is unchanged.

**PITCH/SPEED** (key `0x18`) is passed to `TopScreen_HandleKey`, which opens Roland's panel, page 4. Its level
`0x16` is above ours, so its EXIT (`UI_RequestBack`) comes back to Vamp, and the loop plays on meanwhile.

**Freeze, 2026-12-17.** The user played in TWICE, turned RIFF to ONCE, and the SP froze and shut down. Everything
heard so far, up to 128 notes over minutes, then counted as one riff, and the search for its beat ran in one go in
the panel task, which also serves the buttons and the screen. Its time grows with notes x length: 270 ms on the PC
for 128 notes over 6 minutes, so seconds on the SP. This is the likely cause: the freeze was reproduced only as
that blocking on the PC, and why the SP also shut down isn't explained (the boot code turns the watchdog off).
Now turning RIFF starts listening afresh, the search runs in slices of at most 0.11 ms on the PC (a few ms on the
SP at most), and riffs over 32 s are ignored in ONCE. **Rule: nothing in the panel task may take longer the more was played.**

**Clocks.** Measured on the device over the start screen (one run, 2026-12-17): 1971 ms by `g_sys_time_ms`,
1970 ms by the audio clock the loop uses, 62 page ticks where 65 would be perfect. So both clocks are right,
and the page falls behind only a little. Why the start screen looks uneven is open: the spacing of the ticks
and the way from the bitmap to the LCD (display task) aren't measured. Nothing of the loop depends on it.

**Open case: a new, empty track while something already sets the BPM** (another track, a playing pattern).
It is like the start again, but with the tempo known, so finding the loop should be easier and ONCE and
METER may work differently. To be designed on its own (user, 2026-12-17). What else belongs in the process
later in a song is open too.

Gaps, with proposals:
- **SINGLE with drums:** a hi-hat must not replace the kick. SINGLE replaces only notes of the same
  sample played chromatically; other pads always join.
- **Muting tracks** has no button since SHIFT + BANK selects.
- **DEL with several tracks:** clears the selected one; SHIFT + DEL all of them and the tempo. Undo
  brings a cleared loop back, so DEL needs no question and can be pressed often.
- **Saving:** the prompt waits for a slot (pad), the loop plays on.
- **Letters:** tracks and parts of the chain would both be A, B, C. Parts could be lower case.

## Round 3 (from the user, 2026-12-18, after the first device test of round 2)

- **The chromatic page's counter** sits at the bottom right in two small lines (`VAMP A` over `2/4`), right of the
  pad cells (x 90.., y 49..); Roland's title row, which shows the scale, stays. (Was: the title replaced.)
- **BUS FX and REMAIN** on Vamp's page go to `TopScreen_HandleKey`, down and up, as on the top screen; Vamp's
  page used to drop every key it didn't use.
- **BANK lights:** `BankLights` (`0x8002A7C8`) sets the five BANK LEDs whenever bit 3 of `g_redraw_flags` is
  set, through `Key_Light` (`0x800D4910`, key, mode, level: 0x1F dim, 0xFF full; mode 1 lit, 2 Roland's F-J,
  probably blinking; it sends only a change). Hooked at its entry; while SHIFT is held on Vamp's page or the
  chromatic page (where SHIFT + BANK picks a track), our values follow Roland's (the user's wish: the sample
  banks otherwise). The panel tick sets bit 3 when SHIFT goes down or up, so Roland redraws them:
  the selected track full, other tracks with notes half (0x60), muted ones in mode 2, empty ones dim. A
  proposal; device: how 0x60 and mode 2 look.
- **The chromatic page in Vamp:** the VALUE wheel bends: 25 cents a detent, up to ±2 semitones, through FINE
  on every playing note of the chromatic pad (`Voice_PushParam(_, pad, 0x74, pad FINE + bend)`; FINE has no
  clamp, so 200 cents is 2 semitones), and a note started during a bend starts bent (`hook_voice_set_param`,
  which needs chrom-voices). The bend holds while the wheel turns and glides back to 0 (25 cents per 10 ms)
  0.3 s after the last detent: **a proposal**, an encoder can't spring back by itself. SHIFT, ROLL and REMAIN +
  wheel stay Roland's (fine scroll, root, voice mode). **CTRL 1 scrolls the keys**, absolute over
  `Param_GetRange(0xC0)` (the offset's range: semitones, or scale steps with scale-pads), with a 2-step
  jitter guard; CTRL 2 and 3 do nothing. The effects keep the knobs while an effect display is open.
- **Counter flicker (round 4):** XPage's tick (slot `0x5C`, `XPage_Tick` `0x800735B0`) runs the page's
  tick (`0xD0`), then its items (`0x80195760`: every 100 ms each item's `0x80` and tick); the chromatic
  page's three items have the full screen's rect and repainted over the counter, which was drawn in
  `0xD0` and only when it changed. Now slot `0x5C` is hooked and the counter is drawn after the items on
  every tick. Device: that it stays and doesn't flicker.
- **SHIFT + BANK on the chromatic page** selects and mutes tracks as on Vamp's page (`vamp_chrom_key`).

### Track B over a running beat: why a 3-beat arp over 4/4 rarely loops (2026-12-18, PC)

The user: a 3-beat arp on track B over a 4/4 track A should loop and shift against the 4/4; on the device
it rarely does. `app1/proto/vamp/sim_arp.py` plays arps on B the way a person might, 6 seeds each, A at
120 BPM, and counts a take clean when B holds exactly the notes played, each on its own 3-beat grid:

| take | clean |
|---|---|
| 3 quarters (C E G), TWICE, played twice | 0 of 6: 6 notes are too few, B keeps listening |
| 3 quarters, played 4 or 6 times, ±10-30 ms | 4-6 of 6 |
| 6 eighths, any of the variants below | 5-6 of 6 |
| 12 sixteenths, 6 times, ±30 ms | **0 of 6** (12-14 notes) |
| 12 sixteenths, player 2 % fast or slow against A | 0-2 of 6 |
| any, 25-30 ms spread | about 1 in 6 becomes 4 beats instead of 3 |

What goes wrong, from what B stores (`sim_arp.py 6 x dump`):
- **Neighbouring sixteenths merge into one step** (same `raw`, so a chord: 72+76 at 0.97 beats, 64+67 at 2.44)
  and others go missing: B's grid comes out coarser than what was played.
- **Positions drift:** the first quarter of C E G lands 0.15-0.2 beats late although it was played within
  30 ms; others are pulled away from the beat. My guess, not checked yet: the riff is measured as found
  (its own length, then scaled to whole beats of A's tempo) and its grid fitted on its own, so a riff that
  came out 3.05 beats long spreads its error over every note.
- The common cause: **for track B the tempo and the beat grid are already known** (A's), but B's riff is
  still found as if nothing were known, and only its length is rounded afterwards.

**Direction (to decide with the user):** with a tempo running, place what is played on A's beat grid directly:
its times relative to A's beats, not to the riff's own fit; the length is a whole number of beats chosen
from the repeats (which candidate lengths repeat best); the steps per beat picked against A's beats
(1, 2, 3, 4).

**Questions for the user:**
1. How do you play the arp in: right on the beat 1 of A's bar, anywhere, or after a count-in?
2. When does B know the riff: after two clean passes (TWICE), at a press (ONCE / ONCE + RESTS), or should
   playing on until it fits count too (keep listening and take over once a length repeats)?
3. Should B's length be any whole number of beats (3, 5, 7 ...) or only some, and should a riff that is
   6 beats as played stay 6 (two different halves) or become 3 when the halves match?
4. Is quantizing B to A's grid wanted by default (GRID AUTO = A's beat divided by 1, 2, 3 or 4), or should B
   keep your timing and only the length snap?

## Next, round 2 (from the user, 2026-12-18): in this order

Nothing below is built yet. Each step is tested on the PC, committed, and then the next one starts.

1. ~~**DEL becomes a held modifier; START/END resets the listener.**~~ Built (2026-12-18), tested on the PC
   only, see "Tracks". Hold DEL and press a button:
   - DEL + BANK A–E: clear that track (today DEL alone clears the selected track).
   - DEL + SHIFT: clear everything, as SHIFT + DEL does today.
   - DEL + pad: delete every note of that pad from the active track's bars. On the chromatic
     page a pad is a note, so it deletes that note (proposal). Roland's DEL + pad deletes the sample on the top screen:
     on Vamp's page and while Vamp runs on the chromatic page (`hook_chrom_on_key`) we take the pad first.
   - DEL alone does nothing (no accidental clears).
   - START/END: reset the listener (forget what the recognizer heard, keep the loop). Its key code and
     SUB PAD's: START/END `0x17`, SUB PAD `0x13` (Roland's key name table, page.h).
2. ~~**Knobs depend on the selected track**~~ (decided by the user, 2026-12-18). Built, PC only, see "Swing, grid
   and quantize". The hint and the record
   mode only matter before a track has notes, and swing only after:

   | | Empty track | Track with notes |
   |---|---|---|
   | CTRL 1 | hint: AUTO, 4/4, 3/4 | swing (per track) |
   | CTRL 2 | quantize grid | quantize grid |
   | CTRL 3 | quantize strength | quantize strength |
   | VALUE wheel | record mode: TWICE, ONCE, ONCE + SUB PAD rests (working name) | select a part (sequence edit) |

   No SHIFT page for knobs any more. The grid offers what Roland offers where it quantizes (REC
   SETTING's quantize list, to be read in the firmware): 8ths, 16ths, 8th triplets, ... Grid and
   strength are stored per track too.
3. **A bar counter in chromatic mode:** current bar / total bars (1/4, 2/4, 3/4, 4/4), to see whether
   what you want to play fits or needs COPY first. **Built** (PC preview): while Vamp runs, the
   chromatic page's title "CHROMATIC MODE" becomes `VAMP A  2/4`: the selected track, the part playing
   and the parts in its chain (a "bar" is one part, the unit COPY doubles). Before there is a loop it
   reads `VAMP`. Hooks on the chromatic page's vtable: slots `0xC8` draw (XPage's empty one), `0xCC`
   update (`0x80111F98`, which draws the pad cells, the title at y 2 in font 15 and BANK PAD) and
   `0xD0` tick (`0x80111A90`); after Roland's draw and update the title is drawn again, after his tick
   only when the text changed (`CHROM_TITLE`, VAMP_RAM + 0x24). Rows 1–15 are erased (row 0 is the CPU
   meter's; the pad cells start at y 18, from the constructor's tables at `0x8011300C`). Not while an
   effect is being edited on the page (`Page_HasEfxEdit`). Device: that the tick runs on this page
   (else the count moves only when Roland redraws), and that nothing else of his is under the title.
4. **CHANGE LENGTH, a fifth item in the sequence edit menu** (next to MOVE, DELETE, DUPLICATE, REVERSE):
   built first as the number of bars; the user meant a bar's beats (2026-12-19), see "Sequence edit"
   below.
5. **A third record mode, RESTS:** besides TWICE and ONCE, SUB PAD plays an empty note, a beat that
   lengthens the line with nothing playing. It may make ONCE's silent bar unnecessary; kept as a
   separate mode so the two can be compared. **Built** (PC tests `test_rests.py`), shown as ONCE + RESTS:
   - SUB PAD (key `0x13`) while listening posts a rest to SMPL_TASK (`rest_asked`, `rest_t`), which hears
     it as a note of pad `PAD_REST` (0xFE). The ONCE guess sees it like any note (beat, bar line, end
     pause), the loop doesn't get it, and the listening screen draws it as a short tick. Elsewhere
     SUB PAD does what Roland does.
   - **No silent bar:** the riff ends at the first bar line that passes with nothing on it, neither a
     note nor a rest. A note up to 80 ms late on the bar line still continues the riff (`REST_GRACE`);
     the plan is made 0.1 s after the last event instead of 0.3 s. So to go on past a bar line, play
     on it, or press SUB PAD on it; to end, stop.
   - The loop starts on that bar line after the fact: what it missed by then (up to ~0.1 s) plays at
     once, a little late, the first time only.
   - The METER hint works as in ONCE. Test controls: ONCE on the same input hears no rests (3/4, then
     the silent bar); without the rest on the bar line a 2-bar riff ends after bar 1.
6. **Recording over a running beat is free of its meter, only aligned.** The point of tracks is one
   track in 4/4 and one in 3/4. A new track is recognized with the same three record modes as the
   first loop (TWICE, ONCE, RESTS), with its own length and meter, and starts aligned to the running beat.
   This replaces the "PLAY INTO IT" proposal below. **Built** (PC tests `test_meters.py`, `test_tracks.py`):
   - The tempo is shared (`V->beat`, ticks per beat), the rest is each track's own: `length` (beats x
     the tempo), `beats`, `parts` (steps per beat) and `t0`, in `struct vtrack`. Pass numbers, due
     times and playback are per track, so a 3-beat track and a 4-beat track run side by side.
   - An empty track of one part listens (`vamp_listening()`): the listening screen, the record mode on
     the wheel, METER on CTRL 1. TWICE: the recognizer finds the riff freely, then its length is
     rounded to whole beats of the tempo. ONCE and RESTS: the guess tries only the running beat.
   - It starts on a beat of the running loop (`on_beat`, from `V->anchor`, a beat 1 of the first loop):
     beat 1 of the new track is the beat nearest the riff's first beat, and its grid (steps per beat) is
     fitted at that phase. The notes keep their timing relative to it (QUANT pulls them as usual).
   - The first loop still sets the tempo. While no other track has notes, a take-over (or the METER
     correction of a riff played ONCE) may change it; after that it is fixed.
   - Undo of a track's take-over: the track listens again, the others play on. Switching to an empty
     track, or clearing the selected one, makes the listener start afresh.
   - x2 on an empty track still makes a chain of two empty parts on the selected track's grid, played
     into as before (it doesn't listen, having more than one part).
   - On the chromatic page a listening track reads `VAMP B`.
   - Not done: the page doesn't show a track's meter (the parts show only its letters).

After that, outside Vamp's controls: the Plus note cache ([time-stretch.md](time-stretch.md), "Note cache and
Plus light"), using the 3 MB of audio RAM; later all 7.25 MB inside Vamp.

## Next (from the user, after the first evening of jamming, 2026-12-17)

"Already jamming with it, tons of fun and so easy to get a beat started: just mash a few percussion sounds, x2 it to
4 beats, put a bassline on, off you go." Not built yet, in no fixed order:

- ~~**Undo**~~ (SHIFT + PATTERN SELECT). Built (2026-12-18), tested on the PC only, see "Undo" below.
- ~~**Tracks**~~ (SHIFT + BANK). Built (2026-12-18) with a **proposal** for the open case of a new empty track while
  something already sets the BPM, tested on the PC only: see "Tracks" below.
- ~~**The screen saver fights with Vamp.**~~ Built (2026-12-18), not tested on the device: whenever the page shows
  something new (the loop's position, a hit while listening) it calls `cpage_user_activity()`, as the tuner does
  ([custom-pages.md](custom-pages.md), "Screen saver"). So the saver never starts while a loop plays, and starts as
  usual on a still page.
- ~~**The sample mode row must work in Vamp**~~: BPM SYNC, GATE, LOOP, REVERSE, ROLL. Built (2026-12-18) from the
  decompiler, not tested on the device: see "The sample mode row" below.
- ~~**Sequence edit mode**~~: the VALUE wheel selects a part of the chain (an inverted box around its letter); pressing
  it opens a small menu, chosen with the wheel and a second press: MOVE, DELETE, DUPLICATE, REVERSE. The part that
  plays then needs another mark than the underline, e.g. a small dot above its letter. Built (2026-12-18) as
  described, tested on the PC only: see "Sequence edit" below.
- ~~**Swing**~~ on SHIFT + CTRL 1 (the second page of knobs). Built (2026-12-18), tested on the PC only, see "Swing" below.
- Decided against: unlocking PITCH on the pitch/speed panel in chromatic mode. Roland locks that knob there (stock
  behaviour, checked on the device), and with `chrom-voices` PITCH is added to every chromatic note, so the knob
  would transpose live. Left as Roland has it.

### Tracks

Five tracks, A-E (UX question 8). Everything below that the doc left open is a **proposal**, easy to change:

- **SHIFT + BANK A-E** selects a track (pop-up TRACK B). SHIFT + BANK of the selected track mutes or unmutes it
  (TRACK MUTED / TRACK ON); a muted track keeps its place in time and takes what is played into it.
- **The open case: an empty track while a tempo exists.** Proposal: it is already a loop of one part on the grid of
  the first loop, and what is played goes in at once, as over any loop (rule 2). Nothing is guessed: no recognition,
  ONCE and METER don't apply. For a longer track, x2 first (an empty part doubles too), or play and x2 later. The
  screen says PLAY INTO IT. **Replaced 2026-12-18** (round 2, item 6): an empty track listens with the record
  modes and gets its own meter on the running tempo.
- All tracks share the tempo; since round 2, item 6, each has its own part length, meter and grid, and its own
  chain, so x2 and the sequence edit work on the selected track (1 to 16 parts each).
- **DEL is held, not pressed** (2026-12-18, round 2): **DEL + BANK** clears that track (an empty one: pop-up
  TRACK x IS EMPTY). If no other track has notes, Vamp is back where it began (the user's rule, 2026-12-18):
  no loop and no tempo, so the next riff sets its own instead of being played into the old one (test_meters.py).
  The releases of DEL, and of BANK while DEL is held, don't reach Roland; after a clear the page redraws whole.
  The black screen after a clear (device, 2026-12-18): when Roland's pop-up closes, the screen under it is blank
  until the page draws again, and a still page (no loop running) never did. Every Vamp pop-up now notes when it
  opened, and the page redraws once it has closed. **DEL + SHIFT** (or SHIFT + DEL) clears all
  of them and the tempo. **DEL + pad** deletes every note of that pad from the selected track (on the chromatic page
  a pad is a note, so that note); on Vamp's page the pad doesn't sound, on the chromatic page it does (Roland's
  page plays it before Vamp sees it). Each is one undo step; undo selects the track it restored. DEL alone does
  nothing. On both pages; on the chromatic page through `hook_chrom_on_key` and, for pads, the note capture.
- **START/END** resets the listener: what it heard so far is forgotten (also the ONCE plan), the loop stays.
- REC, QUANT and SWING act on all tracks; what is played goes into the selected one. A note played along with
  another track's note counts as new in the selected track.
- **Screen**: the selected track's chain; at the bottom between BPM and REC OFF the five tracks, small: the selected
  one inverted, empty ones a dot, muted ones struck through.
- Not yet: the BANK lights (`0x800D4910`, see "What the firmware offers"), tracks on the chromatic page (SHIFT + BANK
  there stays Roland's), saving.
- Memory: a track holds up to 448 notes, so Vamp's state is 108 KB of its 120 KB. Tests: `test_tracks.py`.

### Sequence edit

On Vamp's page, with a loop. Pictures of these screens: `app1/proto/vamp/preview.py` (below).

- **VALUE wheel** (keys `0x3F`/`0x40`): the first turn, or a press, selects the part that plays (inverted box). Further
  turns select another one. While a part is selected, the one that plays has a dot above its letter instead of the
  underline.
Words (the user, 2026-12-19): a **bar** is one letter of the chain (the code's "cell" or "part"), a
**beat** one beat in it; a bar's number of beats is its **meter**, which LENGTH sets.

- **VALUE press**: the menu MOVE, DELETE, DUPLICATE, REVERSE, LENGTH, PHASE; the wheel picks, a press does it.
  - MOVE: then each turn moves the part one place (`< MOVE >` at the bottom right); a press or EXIT ends it.
  - DELETE: the part goes. The only part can't (pop-up THE ONLY PART: DEL).
  - DUPLICATE: a copy right after it, which is then selected. Pop-up LOOP IS FULL at 16 parts or 448 notes.
  - REVERSE: its notes mirrored on the grid: the last step becomes the first; the player's timing around each step
    and notes between steps stay as they were. It gets a new letter unless it now equals another part.
  - LENGTH (2026-12-19, the user): the selected bar's beats, 1–16 (`<3 BEATS>` at the bottom right; the wheel
    starts at its beats now), a press does it, EXIT leaves it. Only that bar: if its letter is shared it gets a
    letter of its own, or that of a bar it now equals (same notes and the same beats). Shorter hides the notes past
    the new end (they stay, and play again when the bar is longer again; a note an eighth of a beat early on the
    new end counts as past it); longer adds empty beats. The bar that plays keeps playing; if it is now shorter
    than what has played of it, it goes back by whole beats, so the beat stays where the other tracks have it.
    Stored per letter (`vtrack.lbeats`, 0 = the track's `beats`); bar n no longer starts at `t0 + n x length`:
    `t0` is the start of pass `first` (bar 0), and the bars' lengths add up (`pass_of`, `bar_start`).
  - PHASE (2026-12-19, the user's "phase shift"): each wheel click moves the selected bar's notes a grid step later
    (or earlier), round the bar: what passes its end comes in at its start. A press or EXIT ends it. The player's
    timing around each step stays, as in REVERSE. Named PHASE because ROLL is Roland's button.
- **EXIT** steps back: the menu, moving, the selection, and only then out of Vamp.
- The part that plays when an edit comes goes on playing, wherever it moved; if it was deleted, the next one
  goes on from there. Every edit is one step of undo.
- Review fixes (2026-12-18, an independent read of the diff): after an edit or undo, a note just before or after its
  own pass is judged in the pass that plays its part (it could play twice or be skipped); undo forgets what was heard
  since (a ONCE plan could replace the restored loop); a full loop no longer fills the undo journal with copies.
- How: the panel task hands one edit at a time to SMPL_TASK (`edit_*` in `vamp_state.h`, `vamp_edit` in
  `vamp_engine.c`), which owns the loop. Wheel steps that come while one is still open are dropped.
- Not checked on the device: which way the wheel turns (`0x40` is taken as right), and that the wheel arrives as
  keys on our page as on the chromatic page (`custom-pages.md`); if it comes as encoder messages instead, the
  page's `encoder` callback must take it.
- Tests: `app1/proto/vamp/test_edit.py` (scripted performances on the C code: what must play after each edit).

**Previews.** `python3 app1/proto/vamp/preview.py out.png` compiles `vamp.c` itself with the loop's C code for
the PC (32 bit, so Roland's addresses fit its import words; needs `gcc-multilib`), stubs Roland's functions, plays
a scene to it (a riff twice, x2, a part over it, the edit menu, SWING, undo) and draws what the page draws with
the SP's own fonts (`spfont.py`, so the firmware and Pillow).

### The sample mode row

Keys `0x1D`..`0x21`. Their names come from Roland's key name table (`0x802E7458`, one string per key code,
PAD1 .. SHIFT; it agrees with every code read off the device). On 2026-12-18 night they had been guessed from the
handler and GATE and REVERSE were swapped; the parameter names below are still guesses:

| Key | Button | What Roland's handler does with the selected pad (`Page_SelectedPad`, XPage slot `0x14C`) |
|---|---|---|
| `0x1D` | BPM SYNC | toggles pad param `0x6E` TEMPO SYNC; SHIFT: all pads of the bank, pop-up BANK x SYNC ON/OFF |
| `0x1E` | GATE | toggles `0x6A`; SHIFT: the whole bank; with VALUE held param `0x100` |
| `0x1F` | LOOP | cycles `0x6B` together with `0x75` PLAY (`FUN_801339C8`) |
| `0x20` | REVERSE | toggles bit 0 of `0x75`. SHIFT: a pad mute mode, only on the top screen (Roland checks the page) |
| `0x21` | ROLL | on release, `0x91` for the held pads (`FUN_80135D40`); SHIFT: the roll rate `0x7B` (1-10) with a pop-up |

Vamp's page did nothing with them. Now it does what the top screen does (`TopScreen_KeyDown`/`_KeyUp`): presses of all
five and releases of REVERSE and ROLL go to `TopScreen_HandleKey`. The filters the top screen runs first
(`FUN_8005A8B8`, `FUN_800C3F30`) act only in a MIDI controller mode (pick store `0x5D` = 2). On the chromatic page
Roland's own rules stay: it passes GATE, LOOP and REVERSE and ignores BPM SYNC and ROLL. The loop plays pads
through `Note_Play` like a pattern, so their GATE, LOOP and REVERSE settings apply to it too.
**To check on the device:** that the button names match, the lights, and ROLL while a pad is held.

### Swing, grid and quantize (per track)

Knobs since 2026-12-18 (round 2, the user's layout): on an empty track CTRL 1 is the hint (METER) and the VALUE
wheel the record mode; on a track with notes CTRL 1 is SWING and the wheel selects a part. CTRL 2 is GRID and
CTRL 3 QUANT on both. Changed again in round 4 (2026-12-18, the user): CTRL 2 is REC (SINGLE / CHORD,
otherwise forgotten), and GRID moved to CTRL 1 of a second page, shown while SHIFT is held. SWING, GRID and QUANT belong to the selected track: selecting
another track loads its values onto the screen (knobs are pots, so a knob takes over again when moved).

- **GRID**, where QUANT pulls the notes: AUTO is the riff's own grid (what the recognizer found, finer per
  note); the others are Roland's pattern quantize grids (pattern param `0x3A` QTIZE RESO, its texts in
  `FUN_800C6CB0`: GRID 32, 16.3, 16, 8.3, 8, 4.3, 4; "8.3" = 8th triplets). Roland also has STRENGTH (`0x3B`),
  SHUFFLE 16 or 8 (`0x3C`, which steps swing) and SHFL RATE (`0x3D`, 50 = straight).
- **QUANT**: 0..100 % of the way to the grid step. Raw timing is kept, so all three can be turned back.
- **SWING**, OFF (50 %) to 75 %, is a displacement of where a quantized note lands; the grid stays straight
  (the user, 2026-12-18). A note whose grid step is every second step of 8ths (16ths when the grid is 16 or
  finer, or AUTO with a riff in 16ths) comes (swing − 50) % of two steps later: 66 % a triplet feel, 75 % a
  dotted one. Triplet grids don't swing; steps of a finer grid between two swing steps don't move.
- Tests (C code): `test_swing.py` (a bar of 8ths at 50, 58, 66, 75 %), `test_grid.py` (every grid with
  QUANT 100 %; swing on track B leaves A straight; back on A the knobs show A's settings).

### Undo

SHIFT + PATTERN SELECT, on Vamp's page and on the chromatic page while Vamp runs (there it replaces whatever
Roland does with that pair). Pop-up UNDO, or NOTHING TO UNDO. `vamp_undo.c`.

- **What one press undoes:** the take-over (back to listening, the riff forgotten), x2, DEL of a loop (it comes
  back, in time, as if it had played on), and the notes played into the loop, **one cycle of the whole loop at a
  time**, like the layers of an audio looper. A note that replaced another (SINGLE) comes back with its take. Notes
  played while the recognizer was busy belong to the take-over.
- **Not undone:** QUANT (the raw timing is kept anyway), REC on/off, and METER correcting a loop that is still the
  bare riff played ONCE.
- **How:** before each edit, a snapshot of the loop (its header and only the notes it has) goes into a ring of
  48 KB; undo takes the newest. Typical loops need 1-3 KB, so dozens of steps; a full loop (448 notes) 10.8 KB,
  so 4. When the ring is full, the oldest go. Leaving Vamp forgets them.
- No redo yet: SHIFT + PATTERN SELECT is "UNDO/REDO" in Roland's patterns, but a single toggle doesn't fit many
  steps. A proposal: redo on SHIFT + PATTERN EDIT, or none.
- Tests: `app1/proto/vamp/test_undo.py` (scripted performances on the C code, as `test_engine.py`; and the ring).
  The payload grew to 256 KB for this (`payload-ram.md`), Vamp's state is 63 KB.

## UX questions

Proposals are starting points, not decisions.

| # | Question | Proposal | Decided |
|---|---|---|---|
| 1 | Does the loop start by itself? | See "Take over" below. | **Yes** (2026-12-17): as soon as a repeating pattern is detected, it plays. |
| 2 | Riff played only once, then REC pressed: loop from the first note to the press, like a normal looper? | Optional extra. It needs a well-timed press, which take over is meant to avoid. | |
| 3 | Where is beat 1? | The first note played. Correct it afterwards if there was a pickup. | |
| 4 | The BPM is half or double | VALUE wheel switches between the plausible readings. | |
| 5 | Quantize | Applied on playback with a strength, raw timing kept. Default to be found by ear. | |
| 6 | How does track 2 start recording? | Open: press an empty BANK button, or REC for the next free track. | |
| 7 | Discard or redo a take | Open: DEL, or SHIFT + BANK. | |
| 8 | 5 or 10 tracks (A–E, or also F–J)? | 5. | |
| 9 | Does the loop keep playing after leaving the page? | Open. | |

### Take over

The loop starts by itself once a repetition is detected. Nothing has to be pressed in time.

The known limit: after A A, nobody can tell whether the player means "A" or the first half of
"A A A B". Take over then loops A. For a part B, press ×2 and play it in the second half.

Proposal for the moment of take over, when the player is usually still playing the riff: for
notes that are in both, whichever comes first sounds and the other is dropped. So nothing
doubles, and the player can simply stop and the riff goes on.

Proposal for REC as a second, optional way: it means "loop what you have found", and **its timing
doesn't matter**. Length and beat come from the notes, not from the press. The loop joins at the
position the riff has reached by then. With take over switched off, this allows playing A A A B
twice and then pressing REC at any moment.

### Two kinds of polyphony

Working names, to be decided:

| | Meaning | Values | Scope |
|---|---|---|---|
| **NOTES** ("attack polyphony") | how many notes may start at the same time | SINGLE or CHORD, nothing between | per track |
| **VOICES** ("tail polyphony") | how many notes of an instrument may sound at the same time | a count | per instrument, over all tracks |

VOICES largely exists: the MONO / LEGATO / POLY limit of the [chromatic voices](chromatic-mode.md)
already counts per sample, over live, pattern and MIDI notes. NOTES is new and belongs to
the recording. SINGLE also tells the variation feature that a new note *replaces* the old one
at that beat, where CHORD would add it.

## Recognition

Input: a list of notes (time, pitch, velocity, length). With a few dozen notes, comparing
every pair is cheap, so there's no need for autocorrelation of an audio-like signal.

1. **Candidate lengths:** the time differences between notes of the same pitch. A true loop
   length shows up many times.
2. **Score** each candidate length L: shift the notes by L and count how many land on a note of
   the same pitch within a tolerance. Missing and extra notes cost points. This is an
   autocorrelation on events.
3. **Choose** the shortest L that explains the notes nearly as well as any longer one. Multiples
   of L always score well too.
4. **Refine** L by a least-squares fit over all matched notes, which averages out timing errors.
5. **Beats in L:** try 2, 3, 4, 6, 8, 12, 16, … beats, within the sequencer's 40–200 BPM. Prefer
   those where the notes fall on a 1/16 or triplet grid, and tempos around 80–160 BPM.
6. **Pick the notes** for the loop: the last full pass first; averaging passes is an experiment.

### Prototype (2026-12-17)

`app1/proto/vamp/`: `record.py` (recordings into `riffs/`), `detect.py` (the recognizer, hears
notes one at a time), `riffs.py` (variations of the recordings and synthetic riffs),
`evaluate.py` (scores), `evaluate_grow.py`, `engine.py` and `live.py` (the looper), `tune_beats.py` (weights of the beat count; slow).

What testing changed against the outline above:
- **Clean or imperfect repeat.** After a clean repeat, take over at once. After an imperfect one
  wait for 2.5 passes, because A A' (same phrase, other ending) looks just like a mistake. If the
  last pass is more like the one before the previous one, it is an ending: the loop is longer.
- **One repeated note** is no loop until it was played 16 times. A bassline that ends and begins on
  the same root otherwise triggers in the middle.
- **The expected time follows the player**, so passes may differ in length by several percent.

Scores on 1000 generated riffs, with weights tuned on other seeds (`--seed 7 -n 200`):

| | right length | real shorter repeat | wrong | nothing found | tempo right, if length right |
|---|---|---|---|---|---|
| variations of the recordings | 67% | 27% | 2% | 4% | 97% |
| synthetic | 81% | 2% | 10% | 6% | 78% |
| noodling without a loop | | | 0% | 100% | |

Take over comes after about 1.9 passes. Nearly all wrong loops are half of an A A' phrase. The
variations come from four recordings by one player that also guided the design, so 97% is
optimistic. Beat 1 is found in 80-90%; it fails when the riff starts after noodling.

**A minimum loop length doesn't solve A A B.** From 0.9 s to 3 s, right answers drop from 80% to 55%
(short riffs get lost), and the recorded A A A A B B B B still loops a part.

**So take over early and make the loop longer afterwards.** The player does that with ×2, below.
Doing it automatically also worked (`Recognizer.grow` and the shelved "evolve") but isn't used.

### The loop: three rules

Decided by the user (2026-12-17), after a version that worked out the loop's length by itself had
become impossible to predict. Built in `engine.py`, checked by `test_engine.py`, playable with
`live.py` (the PC loops through the SP over USB MIDI).

1. **Play a riff twice and it loops.** This is the only thing that is guessed.
2. **What you play over the loop goes into it** and comes back on the next round.
3. **Only ×2 makes the loop longer.** A becomes A A; play something in the second half: A B. ×2
   again: A B A B; change the last pass: A B A C. At most 16 passes. The pass that is playing when
   ×2 is pressed stays in the first half, so the press needs no exact timing.

No further detectors: if something is hard to do with these rules, add a control, not a guess.

Details:
- NOTES = SINGLE: a note played together with a loop note replaces it. CHORD: it joins. Key `c`.
- Playing the loop's own notes changes nothing. While the player plays along, a note of the same
  pitch may be up to 0.8 of the usual note spacing (at most 0.2 s) off; the engine follows how
  early or late they are. A single note on its own has to be closer, else it is a new note.
- While the player plays along, the loop waits 60 ms for them, so that nothing sounds twice. When
  they stop, one note is therefore late, once. To be smoothed out later.
- Quantize grid and strength become settings in the UI. No undo for now, so a wrong note stays
  until it is played over (SINGLE) or the loop is cleared.
- **Recording off** (key `r`): the loop stays as it is and the player solos over it. ×2 still works.
  Clearing the loop switches recording on again.
- Open: which button is ×2 on the SP, and whether a ÷2 is needed.

### Beats on ordinary pads

The user (2026-12-17, first device test): tapping a beat on plain pads as the first recording starts no loop.
**Solved with the next version** ("the beats work now"), though the cause was never proven. Plain pads do reach the capture according to the code (event type 4, passed on as
10), and simulated beats loop in our code. But beats took long: one pad alone needed 16 hits (3.8 bars), and
kick and snare on 1 and 2 took 2.5 to 3.6 passes.

- Now one pad alone loops after 8 steady hits, or 5 with a rhythm (`same_hits`, `same_rhythm`): 1.8 to 2
  passes. Chromatic notes still need 16, and kick and snare alone take as long as before.
- The ticks on the listening screen show that hits are heard.
- `test_beats.py` plays ten beats tight, loose and with mistakes. Weak spot: beats whose halves are nearly
  the same loop at half the length, losing the difference ("rock with hats", right in 56 % when loose and
  22 % with mistakes). Stricter settings helped one beat and hurt others, so they stay.

### ONCE: the riff played a single time

The user's idea (2026-12-17), a mode next to playing it twice: **[riff, with its end pause] [one bar
of silence] [A] [A] [A]**. Key `o` in `live.py`, logic in `once.py` and `engine.py`.

- Nothing repeats, so the length can't be measured. It is guessed: the spacing of the notes gives the
  beat, and the loop ends on a bar line after the last note.
- The silent bar shows that the player has stopped. A note during it means that the riff goes on, so
  rests inside the riff are fine.
- **Hint: AUTO, 4/4 or 3/4** (key `m`). It also corrects a loop that has already started, until
  something is played over it or ×2 is pressed.
- Afterwards the loop behaves as above.
- Known limit: an end pause of a whole bar or more can't be heard, and neither can a pickup.
- `tune_once.py` scores it on single passes of the recorded, varied and synthetic riffs.

### Shelved: evolve

The earlier version, in `evolve.py` with `test_evolve.py`: the loop grows and changes by itself from
what is played over it (A A, then B four times, gives A A A A B B B B; a solo turns into a 16-pass
loop). Soloing over it was fun because it was unpredictable, but it was confusing as the normal way to
work. The user wants to come back to it later and make it **really wacky** on purpose.

Expected problems:
- **BPM is ambiguous by nature.** The same loop can be 4 beats at 80 or 8 at 160, hence question 4.
- **3/4 or 4/4** matters less than it seems: the loop only needs a number of beats. It mostly
  matters for a metronome and for saving.
- **One repeated note** gives many equally good lengths.
- **Later tracks** are easier: tempo is known, so L only has to snap to whole beats.

## Different lengths and saving

Each track plays at `position mod its length`. Together they repeat after the least common
multiple: 3 and 4 beats after 12 beats (3 bars of 4/4). Roland's patterns hold up to 64 bars, so
save the full cycle if it fits. Otherwise ask for a length and cut there (4, 5, 6 and 7 beats
need 420 beats, 105 bars of 4/4).

## What the firmware offers (v5.52)

Read from the decompiler on 2026-12-17; **none of it tested on a device.**

| Need | Found |
|---|---|
| **Which task** | SMPL_TASK (priority 6) plays both pads (its event 0) and pattern notes (event 9), so a loop can run there without locks. |
| **Catch notes** | `0x800BD5A0`, called by `PadEvent_Handle` for every press and release: pad, type (`0x0C` chromatic), velocity and the final note byte. Events carry the pad, so changing instruments needs no new format. |
| **Play notes** | `0x80067A68 (type, pad, velocity, note byte)`; type `0x14` is a pattern note, velocity 0 a release. Called in SMPL_TASK. |
| **Clock** | `SeqClock_Tick` (`0x80004F70`) adds `0x20` to `0x8059226C` on each call, apparently every 64 audio frames (1.33 ms), also with the sequencer stopped. Position in ticks: `0x80592258`. |
| **Resolution** | 480 ticks per beat, inferred from the shuffle tables (`0x8000DD78`) and the tempo arithmetic. |
| **Tempo** | `0x80011B48 (BPM × 100)`, accepts 4000–20000; current value `0x80592250`. |
| **Sequencer state** | byte `0x80592244`, read by `0x800C1A50`; 2 and 3 seem to mean running. |
| **BANK LEDs** | `0x8002A7C8` computes {mode, brightness} for the five and sends them with `0x800D4910 (key, mode, level)`. Mode 1 is used for banks A–E, 2 for F–J (probably blinking). `0x1F` is dim, `0xFF` full. |
| **REC** | `ChromPage_OnKey` (`0x801120D8`), key `0x1B`. Already used while a pattern is being recorded and while Roland's looper is on. With neither, it appears to do nothing on the plain chromatic page. BANK keys do nothing there. |
| **Save** | Project files `PTN/PTN%05d.BIN`. Format and the call that writes one are unknown. |
| **Time signature** | Roland's setting covers 1/4 to 7/4 (changelog). |

### Constraints

- MONO, LEGATO and the POLY limit count per sample, which is the wanted behaviour (VOICES
  above). It means that playing live over a loop of the *same* MONO sample cuts the loop's note
  off. For independent voices, raise the limit or copy the sample to a second pad.
- A release is matched by sample and pitch, so live and looped notes of the same pitch can stop
  each other.
- There are 32 voices in total, and VARI Plus voices are expensive. Measure with the
  [CPU meter](cpu-meter.md) once several tracks run.
- The page must still play the pads: forward them to Roland's shared pad routine
  ([custom-pages.md](custom-pages.md)), and open Roland's own chromatic page.
- BANK A + BANK B opens the tuner on the top screen. It must not do so here.

## Plan

Each step ends with feedback from the user before the next one starts.

1. **Recognition on the PC.** Python prototype in `app1/proto/vamp/`. Test on generated riffs with
   timing errors and wrong notes, and on real playing: the SP sends chromatic notes over USB MIDI
   (channel 16), so riffs can be recorded without changing the firmware (`record.py`).
   *Done when* length and BPM are right on the user's own riffs often enough to be fun; the
   target is set after the first recordings.
2. **Try the UX with the PC in the loop.** The script listens to the SP and plays the loop back
   into it over USB MIDI (channel 16, notes 36–60). Settles questions 1–5 by playing, before any
   firmware work.
3. **Firmware probes**, each small and tested on the device: catch notes with timestamps, play a
   note from our code, read the clock, set a BANK LED, take over REC.
4. **One track on the device.** REC, play, recognize, loop, show BPM and length, clear, exit.
   The recognition is C that also compiles on the PC and must pass the tests from step 1.
5. **Follow a playing pattern:** take its BPM and beat.
6. **Several tracks:** BANK buttons, mute, LEDs, changing instruments. Measure CPU load.
7. **Save to pattern.** Needs the file format or Roland's own write path, the largest unknown.
8. **Different lengths** beyond simple multiples, and their saving.
9. **Polyphony** per track. (Variations are part of the loop since ×2.)

Step 7 can move ahead of 6 if saving one track matters more than layering.

## Open research

- Does USB MIDI out of chromatic notes need a setting (SysParam `0x1C5`), and how much does USB
  add to the timing error?
- Is `0x8059226C` really steady in every sequencer state, and with external MIDI clock?
- What writes a pattern file, and what does an event look like in it?
