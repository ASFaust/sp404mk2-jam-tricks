# Vamp and Roland's pages: which key goes where

Draft 2026-12-18 (backlog round 5, items 6–8), for the user to review: "does that make sense?" and
"does it come back to Vamp?". Source: the decompiled `TopScreen_HandleKey` (`0x800C9788`) of v5.52.
The "Measured" section below is from the emulator (emulator.md, `app1/emu/probe_keys.py`); the
table under it was the draft from the decompiler, kept for its notes.

## Vamp is a mode (the rules, 2026-12-18)

Agreed with the user: Vamp is more than one more page.

1. **Vamp's page is home** while Vamp runs; it stands in for the top screen.
2. **Roland's pages are side trips:** START/END, PITCH/SPEED, RESAMPLE, the effect displays, the
   chromatic page, ... Every way out of them leads back to Vamp's page.
3. **Some of Roland's features are off** in Vamp: sampling (REC, SHIFT + REC), copy (COPY,
   SHIFT + COPY), pattern select. REC and COPY are Vamp's own. On Roland's pages while Vamp runs,
   PATTERN SELECT and COPY do nothing (`hook_ui_message`); REC there stays (resampling).
   Chromatic is on Vamp's own page (SHIFT + pad 4), not Roland's chromatic page.
4. **One way out:** EXIT on Vamp's page (with SHIFT or DEL held too). It stops the loop.

How it is kept:
- `hook_request_page`: a page that asks for the top screen while Vamp is requested gets Vamp's page.
- `vamp_panel_tick`: if the top screen shows anyway (a way that doesn't ask for it: SHIFT + EXIT on
  page 8, which SHIFT + START/END opens), Vamp's page is opened again.
- Checked by `app1/emu/fuzz_vamp.py` (random keys, pads, SHIFT and DEL held through several
  presses, let go in any order) and `explore_vamp.py` (every key from every screen, breadth-first).

## How a page opened from Vamp comes back

Vamp's page lives on the borrowed page id 93 (custom-pages.md). When a Roland page opens on top of
it, Vamp stays requested; when that page leaves with "back" (`UI_RequestBack`, request `0xFFFE`),
the UI builds id 93 again and it is Vamp. That is how PITCH/SPEED and the chromatic page come back
today. A page that leaves by requesting the top screen (id 1) instead goes to the top screen, and
Vamp is gone: those are the ones a test has to find, and the fix there is a hook.

## Passing keys through

Proposal (item 6): Vamp's page hands every key it doesn't own to `TopScreen_HandleKey`, as the top
screen would. Its virtual calls on the page (slot `0x14C`, the current pad, 16 times; `0x150`,
`0x154`) are the same functions in XPage, the top screen and the chromatic page, so they work on
Vamp's page too (checked in the vtables).

One known catch: some keys add a small display item to the page they are called on (BUS FX: a
"BUS FX 1/2" item through `FUN_800C4A18(page + 0x38, 5, ...)`, kept in `DAT_805925A0`). Vamp's
own draw clears the screen after the items, so on Vamp's page that display may never show; this is
the likely reason BUS FX "doesn't toggle properly" there (the state, pick 0x3A/0x3B, does change).
Fix: draw the page's items after Vamp's draw, or keep Vamp's draw from clearing what they drew.

## Measured (emulator, 2026-12-18, with the pass-through)

A key pressed once on the top screen and in Vamp, then EXIT; page ids as `UI_GetCurrentPage` reads
them. Keys that stay on their screen (banks, sample mode row, HOLD, EXT SOURCE, REMAIN, MARK, VALUE,
PATTERN EDIT, RECORD SETTING) are left out: in Vamp they stay on page 93 and EXIT leaves Vamp.

| Key | Top screen: page, EXIT | Vamp: page, EXIT |
|---|---|---|
| START/END | 5, top | 5, **Vamp** |
| PITCH/SPEED | 4, top | 4, **Vamp** |
| RESAMPLE | 14, top | 14, **Vamp** |
| PATTERN SELECT | 17, stays 17 | 17, stays 17 (as on the top screen) |
| REC | 13 (sampling), top | Vamp's REC ON/OFF |
| COPY, DEL | 50 (choose a pad), top | Vamp's |
| effect buttons | effect display, top | effect display, **Vamp** |
| BUS FX | BUS FX display | the same display; toggles as on the top screen |

Open questions for the user: SHIFT + REC / SHIFT + COPY for Roland's sampling and copy from Vamp?
PATTERN SELECT keeps you on page 17 until another key: fine as on the top screen?

## The table

Keys as in `app1/payload/page.h`. "Page" is the id `TopScreen_HandleKey` requests (decimal).

| Key | On the top screen (decompiled) | Vamp today | Proposal |
|---|---|---|---|
| BUS FX | toggles which bus the effect buttons drive (+ the BUS FX item); SHIFT: page 36; VALUE press: pick 0x5B; REMAIN: swaps bus 1/2 settings | passed on (BUS FX, REMAIN) | pass, fix the item drawing |
| HOLD | hold; with SHIFT: page 35 (or none) | swallowed | pass |
| EXT SOURCE | input on/off; with some conditions page 22; REMAIN + EXT SOURCE: input FX | swallowed | pass |
| PATTERN SELECT | page 17 (or 20) | SHIFT + it: Vamp's undo | pass without SHIFT; keep undo |
| REC SETTING | page 30 | Vamp: SINGLE / CHORD | Vamp's (CTRL 2 too now) |
| START/END | page 8; SHIFT: page 5 | nothing (was the listener reset) | pass: the sample's start/end/loop page |
| PITCH/SPEED | page 16; SHIFT: page 4 or 43 | passed on | pass |
| MARK / SKIP BACK | page 6, or 39 with the looper | swallowed | pass (skip-back) |
| DEL | delete | Vamp's (DEL + BANK/SHIFT/pad, alone: listener reset) | Vamp's |
| REC | page 13 (sampling) | Vamp's (REC ON/OFF) | Vamp's; sampling through SHIFT + REC? to decide |
| RESAMPLE | page 14 (or 58) | swallowed | pass |
| BPM SYNC, GATE, LOOP, REVERSE, ROLL | the current pad's mode row | passed on (sample mode row) | pass |
| EXIT | to the top screen (page 1) | leaves Vamp | Vamp's |
| COPY | page 50 | Vamp's (x2) | Vamp's; Roland's copy through SHIFT + COPY? to decide |
| REMAIN | REMAIN + pad: remap the pad to the current bus; page 34 with SHIFT | REMAIN + pad passed on | pass (and in chromatic: voices with the wheel, item 5) |
| BANK A–E | bank; SHIFT + D/E: DJ mode (31) / page 38 | bank passed; SHIFT + BANK: Vamp's tracks | keep |
| Effect buttons | effect on/off, effect page 74 | Vamp's own variant (effect_key) | keep |
| SUB PAD | plays the current pad | in ONCE + RESTS: a rest | keep |

Pages to name (from their handlers, next step): 4, 5, 6, 8, 13, 14, 16, 17, 20, 22, 30, 34, 35, 36,
38, 39, 43, 50, 58.

## Tests to write once the emulator runs (backlog item 7)

For every "pass" row: open Vamp (BANK B + BANK C), press the key, check the page id at `0x80245880`
is the one in the table and the screen isn't blank; press EXIT, check the page id is 93 with Vamp's
page object, and that Vamp's loop still runs (its clock moves). For Vamp's own keys: that they do
what Vamp says and no Roland page opens.
