# Sample info on the main screen (patches `sample-info`, `sample-knobs`)

Why: when you select a pad, the main screen shows almost nothing but that pad's BPM, in digits
48 pixels high. `sample-info` shows the sample's name, the BPM at a normal size, and the pad's
SPEED, PITCH and VOLUME in the same area. The name is the one REMAIN shows ("Name").
`sample-knobs` adds to that: on the main screen the CTRL 1-3 knobs set those three values, as
on the pitch/speed panel, instead of opening the effect display. The two are alternatives
(group `sample-info`); on the website the knobs are a switch in the Sample info card.

**Status:** first device test 2026-11-14 (`sample-knobs` with the public patches): the layout
works (name, BPM, three columns), CTRL 1 SPEED and CTRL 3 VOLUME as intended. CTRL 2 on a VINYL
pad changed SPEED, as on the panel and as it should: with VINYL, pitch and tempo move
together through SPEED. But the PITCH column stayed at 0, since it showed param `0x73`. It now
shows 1200 · log2(SPEED / 10000) cents for VINYL pads (70.7 % → `-6`), confirmed on the
device the same day. The knobs then felt unreliable with a pickup; with jump (below) they work
on the device (2026-11-14).

## What it shows

From the top of the area where Roland draws the BPM, between x = 22 (right of the indicators on
the left edge) and his right edge (x = 115, or 125 beside the side panel):

1. The **name**, in the largest of BB1 (12×14), SS1 (11×12), PP1 (8×10), P (6×7) or 3x5_P
   it fits in. The width is measured, not guessed. A name too wide even for 3x5_P is cut.
2. The **BPM**: Roland's own text, without the spaces he puts between the digits for the
   seven-segment font, in S2 (12×13), with a small "BPM" after it. It is the same number as
   before: the speed-adjusted BPM, or the synced one with TEMPO SYNC on. An empty pad shows
   "---" and no line 3.
3. Three columns, in the order of the knobs above the screen: **SPEED** (`100%`, `87.5%`, or
   `SYNC` when TEMPO SYNC is on), **PITCH** (semitones, with FINE as hundredths: PITCH −2,
   FINE +25 → `-1.75`; with VINYL on, the pitch SPEED gives, 12 · log2(SPEED), since PITCH
   isn't what changes there) and **VOLUME** (0..127). Labels in 3x5_P, values in P. In layout 2 the
   lines take y 12..25 (name in BB1), 28..40 (BPM), 44..57 (columns); the bar below starts at 60.

While key `0x12` is held, Roland shows a tempo in that place instead of the pad's BPM
(`Key_IsHeld(0x12)` branch in `FUN_8014A740`). That still uses the large digits.

## How it works

The main screen (page 1, `vt_TopScreen`) has two layout items (`FUN_80183908`, slot 0x118):
the main display item (0xE4 bytes, `MainItem_ctor` `0x8014AE10`, vtable `0x80226E38`) and a
bar at (7, 60)–(120, 63). The item's draw (slot 0x60, `MainScreen_DrawStatusLine`
`0x8014A018`) calls the status line (`FUN_8014A4A8`, `FUN_80149C60`) and `MainItem_DrawBpm`
(`0x8014A740`), which:

- takes the pad: bank = param 0, pad = param 1 (0 on the first draw after a bank change),
  index bank × 16 + pad, stored at item `+0xA4`;
- reads ORIGINAL BPM (pad param `0x6F`, × 100), TEMPO SYNC (`0x6E`), SPEED (`0x76`, % × 100) and
  the tempo, and formats the BPM with `"%.0f"`; an empty pad gives `"---"`;
- spaces the characters out and sets font 28 (7SEG404SX2, 35×48);
- clears the area and draws with `Ctx_DrawTextRight(ctx, x, y, text)` at `0x8014AA98`. The layout
  (item `+0xA8`, 2 after construction) chooses x, y and the cleared area: 2 → (115, 14), below
  the status bar; 1 → (125, 10), beside a side panel at x 0..19; 0 → (115, 10);
- then draws the pattern box, a blinking marker and the lock icon on the left, over whatever
  the BPM covered.

| Change | Where | What |
|---|---|---|
| the call | `0x8014AA98`: `bl Ctx_DrawTextRight` → `ldr.w pc, [pc, #0x418]` | all three layouts reach this one call |
| the address | padding word `0x8014AEB4` (after the item constructor's `pop {r4-r6, pc}`, no references) | `hook_top_bpm` |
| trampoline | `hook_top_bpm` (`app1/payload/hooks.S`) | `sampleinfo_draw(ctx, x, y, text, r9)`, then on at `0x8014AA9C` (import `TopBpm_cont`); `r9` holds the item for the whole function |
| drawing | `sampleinfo_draw` (`app1/payload/sampleinfo.c`) | the three lines above; leaves font 28 set, as Roland did |

## The knobs (`sample-knobs`)

Stock, on the main screen (`vt_TopScreen` slot `0xE4`, `TopScreen_Knob` `0x80183C48`, args
`(page, knob 1..3, position 0..127)`): in the normal mode (pick store `0x5D` = 0) every knob
goes to `FUN_800CC030`, which looks at the selected effect bus (pick store `0x3A`), returns
without doing anything if that bus has no effect on (`FUN_800DA010(.., 0x27C, bus)`), else
opens the effect display (`FUN_800BD800`) and passes the knob to the effect edit object
(`FUN_80147A20`, with its own pickup). The other modes of the screen (`0x5D` = 1, 2) use the
knobs for other things. About 20 other pages fall back to `FUN_800CC030` themselves; the
effect page (74) takes knobs in its effect edit item (its own slot `0xE4` just returns 1).

The pitch/speed panel (vtable `0x8021F0B4`; slot `0xE0` `PitchPanel_OnWheel`, `0xE4`
`PitchPanel_OnKnob` `0x800F8DB8`, `0x164` `PitchPanel_KnobValue` `0x800F9120`, `0x15C`
`PitchPanel_SetFromKnob` `0x800F78F0`) maps the knobs (v = 0..127, integer division; Roland's panel, not our hook):

| knob | plain | SHIFT |
|---|---|---|
| 1 | SPEED `0x76` = 5000 + v·100/127·100 + hundredths kept (50..150 %); nothing under TEMPO SYNC | SPEED hundredths: v·100/128 + whole percent kept |
| 2 | PITCH `0x73` = v·24/127 − 12; nothing in chromatic mode (`0xBF`); with VINYL (`0x77`): SPEED = 10000 · 2^((v·19/127 − 12)/12) | FINE `0x74` = v·200/127 − 100 (VINYL: from panel state; we skip it) |
| 3 | VOLUME `0x69` = v | PAN `0x78` = v·102/127 + 13 |

`FUN_800C15F0` is the panel's pickup (object at `panel + 0x69B·4`): it applies a knob once it
is close to the current value or has passed it since its last position (`0x7FFFFFFF` = no last
position), then follows it. `FUN_80098460` (`PadParam_CopyToLinked`) copies the value to the
pads that PAD LINK (`0x6D`) ties to this one, or to the whole bank, as `DAT_80591B60` says.
In a sub-mode of the panel (`DAT_80591B5C`) the knobs set pad params `0x8A`-`0x8C` (the ratio
modulation of [time-stretch.md](time-stretch.md)).

`hook_top_knob` (`sampleinfo.c`) replaces the slot. It hands over to Roland's when the knob
isn't 1..3, the screen isn't in its normal mode, or `Page_HasEfxEdit(page)` (`FUN_800CE420`:
the effect edit object `DAT_8059259C` is one of the page's items, i.e. an effect is displayed).
Otherwise it maps as in the table (pad = pad store 0 · 16 + pad store 1, as the panel) and
sets the value at once ("jump"). The first version had a pickup like the panel's (take over
only when the knob reaches or passes the value); on the device (2026-11-14) that felt like
dropped turns, especially when turning away from the value first, so the user chose jump. Against
pot jitter, a knob that has rested for 500 ms must move 2 steps before it counts; then every
step counts (`KNOB_RAM`: last position and time per knob). Then
`PadStore_Set`, `PadParam_CopyToLinked`, and `Panel_RequestRedraw` on the main item
(`page + 0x1A6C`, the first item `TopScreen_BuildLayout` creates), since that item doesn't
listen for PITCH, FINE or VOLUME changes.

Found along the way:

- **Pad names:** `PadName_Get` (`0x80184CC0`, `(bank * 16 + pad)`) returns the name the REMAIN
  screen shows (`Param_FormatValue` case `0x81`). It's `FUN_800CECA8(&g_pad_store, pad)`: 24
  bytes per pad at `g_pad_store + 0x6CFC + pad * 0x18` if the pad's word at
  `0x82E495F4 + pad * 0x24` is above 0, else `"EMPTY"`. Pad `0xA1` is a scratch slot, used for the
  pad that `0x802496D8` marks.
- **Pad parameter names** (`Param_GetName`): `0x6E` TEMPO SYNC, `0x6F` ORIGINAL BPM, `0x73`
  PITCH, `0x74` FINE, `0x76` SPEED, `0x77` VINYL, `0x80`/`0x81` NAME, `0x82` Current Sample,
  `0x102` Remaining Time, `0x108` Color.
- **Measuring text:** surface slot `0x13C` `(surface, rect, font, text, length)` returns
  `{0, 0, width − 2, height − 2}` (font < 0: the current one). `DrawTextCentred` uses it. Slot
  `0x54` returns the current font (`surface + 0x18`). Per-character advance:
  `FUN_8003E100(font, ch)`.
- **Fonts:** descriptor byte `+0xE` is 1 for all but S0, S1 and S3 (probably "proportional").
  The BPM font 28 has characters up to `'z'`.

## Open questions (device test)

1. ~~Do the three lines fit in layout 2, and is `y` in `DrawText` the top of the text?~~ Yes
   to both (device photo 2026-11-14).
2. Which layouts (`+0xA8` = 0, 1) does the device actually use, and what changes them?
3. The item redraws on pad changes and on the parameter notifications it listens for
   (`FUN_80149E80`: 0x6E, 0x6F, 0x76 among them, not PITCH `0x73`/FINE `0x74`). Does the
   PITCH value update after the pitch/speed panel closes?
4. What is key `0x12`?
5. Long names: is the largest font that fits readable, or would two lines in a larger font be
   better?
6. Knobs: do the knobs still reach an effect after its effect button opens the effect display?
   (~~Is jump with the 2-step start reliable?~~ Yes, device test 2026-11-14.)
7. Is the pad the knobs edit (pad store 0/1) always the one the screen shows (param 0/1)?
8. `UI_DispatchMessage` (`0x8003B530`) drops CTRL 1-3 events before any page sees them while
   `FUN_8006B430(&DAT_82DFD314)` holds: the word at `0x82DFD318` (field `+4` of a UI mode
   object, vtable `0x8021CAE4`, -1 at boot, `FUN_80044E38`) is >= 0. Stock behaviour, effect
   knobs included. Which modes set it? The device test also saw turns ignored until EXIT
   was pressed, which may be this. A waking screen saver also eats the event that wakes it.
