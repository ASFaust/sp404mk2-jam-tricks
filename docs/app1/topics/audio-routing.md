# Audio routing

How sound moves through the SP-404MKII, seen from the firmware. Written 2026-11-13 to answer
"where is the guitar input?" for the tuner. Sources: our own decompilation of v5.52 APP1
(addresses below), our device measurements, Tallfree's notes, and
[dm-404](https://github.com/nickpetty/dm-404) by nickpetty, which runs Roland's APP1 in an
emulator and logs what it sends to the sound chip. Each claim says where it comes from.

## Two chips

| Chip | What it is | Runs | Does with audio |
|---|---|---|---|
| **i.MX RT1062** | NXP Cortex-M7 microcontroller | APP1 (the firmware we patch) | plays samples: voices, time stretch, the looper, the sound generator, the metronome; records samples |
| **BMC** | Roland's sound chip (part 5100040716, as in the MC-101) | APP0 (encrypted; APP1 uploads it unchanged) | the analog input and outputs, every effect, the final mix, USB audio and USB MIDI |

So the i.MX makes the *dry* sound of the pads and hands it over. Everything you hear as an
effect, and everything that touches the input jack, happens on the BMC. That's why we could
write a new time stretch (it's in the voice rendering on the i.MX), but can't change an
effect's sound.

The two are connected twice:

- **SAI1**, a TDM audio link at 48 kHz: the i.MX sends audio on transmit line 3 and receives on
  one receive line, in blocks of 64 frames (1.33 ms), double-buffered by eDMA (channel 3 for
  transmit, 4 for receive).
- **LPUART3**, a serial line at 1 Mbaud carrying 4-byte packets: parameters (Roland DT1 SysEx),
  LEDs, MIDI, a few system commands (BMC-RE's `bmc-uart.md`), never audio.

## The picture

```
                       i.MX (APP1)                                   BMC (APP0)
              ┌──────────────────────────────┐            ┌────────────────────────────────────┐
 pads, SD ──► │ 32 voice slots (time stretch)│            │ input jack ─► Gain_Input ─► gate    │
              │ looper, sound generator      │            │   ─► input FX (slot 0)              │
              │        │                     │  SAI TX    │   ─► × InputVolume (EXT SOURCE)     │
              │        ▼                     │  line 3    │   ─► joins a bus (Input Bus)        │
              │  g_mix_bus: 7 stereo buses ──┼──────────► │ BUS 1 ─► FX slot 1 ┐                │
              │  + metronome, "in use" mask  │ 16 words   │ BUS 2 ─► FX slot 2 ├─► sum ─► BUS 3 │
              │                              │            │ DRY ───────────────┘   ─► BUS 4 ─►  │──► outputs,
              │                              │  SAI RX    │                    (master FX)      │    USB audio
              │ recorder, skip back,  ◄──────┼─────────── │ RX words 0/1: what is sampled,      │
              │ REC meter, our tuner         │  8 words   │   chosen by ROUTING: Mix or ExtIn   │
              └──────────────────────────────┘            └────────────────────────────────────┘
                         │   parameters (DT1 SysEx), LEDs, MIDI over LPUART3  ▲
                         └────────────────────────────────────────────────────┘
```

## i.MX → BMC: the dry buses (SAI transmit)

The audio task (`Audio_Task`, ITCM `0x1CF78`) waits for eDMA events. On each transmit event it
calls `Audio_Mixer` (ITCM `0x1C2D0`) for the free half-buffer; on each receive event,
`Audio_RxHandler` (ITCM `0x1CA80`). (Decompiled.)

`Audio_Mixer`, per block of 64 frames (decompiled):

1. Clears `g_mix_bus`: 64 frames × 14 channels of int32, i.e. **7 stereo buses**.
2. Renders each of the 32 voice slots into it. Each voice reports which bus pair(s) it used.
3. `Looper_MixBlock`, then `SoundGen_MixBlock`, add their output.
4. Clips every sample to 20 bits (±0x80000, "Audio Clip H/L" in the debug log).
5. Writes transmit **line 3** (buffer `0x20006000` + half): 16 words per frame:

| Word | Content |
|---|---|
| 0–11 | buses 0–5 (L, R each) |
| 12 | metronome click (rendered just before, from `0x82E0B93C`) |
| 13 | bitmask of the buses in use (two bits per bus) |
| 14–15 | bus 6 |

Lines 0–2 are set up but not written by the mixer. Which bus is which: dm-404 saw pads on
BUS 1 play on words 2/3, and takes 4/5 as BUS 2 and 0/1, 6/7 as DRY (not verified by us).
A voice's bus comes from its pad's bus setting.

After the mixer, if `0x833B7004` is set, the same transmit block goes to `FUN_80003518`
(unknown consumer).

## On the BMC: effects, input, mix

We can't read APP0, so this part comes from the parameters APP1 sends and from dm-404's
model of them.

**Parameters.** APP1 drives the BMC with Roland DT1 writes, `F0 41 10 00 00 00 00 08 12
a1 a2 a3 a4 data… sum F7`, each data byte split into nibbles. The generic sender is
`FUN_800D8118(&DAT_80591AAC, id, index, value)`. The system parameter names are in the table
at `0x80245EE4` (ID → name), and `0x8022E1C8` lists the ID ranges of the address blocks (6 bytes
per block: first ID, last ID, …). IDs 33–76 are address `02 00 00 aa`, 77–122 `02 01 00 aa`,
123–162 `02 02 00 aa`, with `aa = 2 × (ID − first ID of the block)`; `Tempo_Master` takes 4
nibbles, so the IDs after it in its block move up by 2. (Checked against dm-404's logged
addresses for `InputVolume`, `InputFxOnOff`, ROUTING, `Tempo_Master` and the effect types.)

| ID | Name | DT1 address | Meaning |
|---|---|---|---|
| 34 (`0x22`) | `InputVolume` | `02 00 00 02` | how much input joins the mix: **EXT SOURCE** |
| 42 | `InputFxOnOff` | `02 00 00 12` | input FX on/off |
| 83 | `Gain_Input` | `02 01 00 0C` | input gain |
| 91 | `Input_NoiseGate` | `02 01 00 1C` | input noise gate |
| **92** | **`Resample_Routing`** | **`02 01 00 1E`** | **what goes back to the i.MX: 0 Mix, 1 ExtIn** |
| 123 | `Tempo_Master` | `02 02 00 00` | BPM × 10 (4 nibbles) |
| 124 | `Effect_BusRouting` | `02 02 00 04` | |
| 125 | `Effect_InputAssign` | `02 02 00 06` | the bus the input joins: 0 DRY, 1 BUS 1, 2 BUS 2 |
| 126–130 | `Effect_FxType0`–`4` | `02 02 00 08…10` | the effect in slot 0 (input FX) and slots 1–4 (BUS 1–4) |

Effect parameters are in region `03` (5 slots × 48 effects; BMC-RE's `bmc-uart.md`).

**Signal flow (dm-404's model, consistent with the parameter names):** the input passes the
input gain and noise gate, then the input FX (slot 0), then is scaled by `InputVolume` and
joins the bus `Effect_InputAssign` names. BUS 1 and BUS 2 go through FX slots 1 and 2; DRY
skips them; then the whole mix goes through BUS 3 and BUS 4 (the master effects, in series)
to the outputs. The BMC is also the USB audio and USB MIDI device: the i.MX only sends it USB
audio settings (`USBAudio_*`, `Gain_UsbInput`).

## BMC → i.MX: what comes back (SAI receive)

The receive buffer (`0x20008000`) holds 64 frames of **8 words**. The firmware reads each word
as a stereo pair of 16-bit samples, left in the high half. (Decompiled; dm-404 counts the same
data as 32-bit slots, so its "words 0/1" are our word 0, and its "2/3" our word 1.)

- **Word 0 is what gets sampled.** Measured with the tuner probe (2026-10-26): with EXT SOURCE
  on, the guitar shows up on word 0, after the input FX, together with the pads. No other word
  moved. dm-404: words 2/3 (our word 1) stayed silent through sampling and resampling standby too.
- **ROUTING decides what word 0 carries** (dm-404, address checked above): INPUT SETTING →
  ROUTING (SHIFT + EXT SOURCE, then CTRL 2) sets `Resample_Routing`:
  **Mix** (0) = the main output, the input in it as its bus made it; **ExtIn** (1) = the input
  alone. dm-404 models ExtIn as after the input FX and at `InputVolume`; that part is their
  stand-in effects engine, not a measurement.
- `Audio_RxHandler` copies one word into `g_rx_selected` (`0x202AD0A0`), keeps peak meters
  (the REC meter), and feeds the recorder, or the looper when it's on. The word is
  `RecCtrl_GetSourceWord(&g_rec_ctrl)` (byte `0x82E0E974`), or word 1 when `0x82E011A8` is set.
  Who sets them is still unknown ([tuner.md](tuner.md)).

So the raw input never passes through the i.MX on its way to the outputs. The i.MX only sees
it if the BMC sends it back, and then only in the form ROUTING picks.

## EXT SOURCE, traced

`ExtSource_Toggle` (`0x80134A98`, what the button calls; decompiled):

1. `PickStore_Set(&g_pick_store, 0x25, on)`, the state the button light shows.
2. Posts a pad event of type `0x19` for "pad" `0xA0`. EXT SOURCE is handled like a 161st pad:
   pattern recording stores it (`PadEvent_Handle` case `0x19`), and it has a mute flag like a
   pad (`Param 0xF8`, index `0xA0`).

`PickStore_Set` case `0x25` then tells the BMC: on → `FUN_800D8118(…, 0x22, 0, value)` with
the stored input volume (`FUN_800DA010(&DAT_82DFEED0, 0x22, −1)`, the system settings store);
off, or muted → value 0. So EXT SOURCE doesn't route anything through the i.MX: it sets one
level on the BMC. dm-404 adds that APP1 also sends `InputVolume` = 0xFF while sampling is armed
or INPUT SETTING is open, which is why sampling hears the input with EXT SOURCE off.

## What this means for the tuner

- Today the tuner listens to word 0 with ROUTING at its default, Mix: the input after the input
  FX plus everything playing.
- **ExtIn is the input alone.** With ROUTING on ExtIn, the same word 0 carries only the guitar.
  The tuner could switch `Resample_Routing` to 1 while it's open (`FUN_800D8118(&DAT_80591AAC,
  92, 0, 1)`) and put the user's setting back on close.
- Still open, for the device: is ExtIn before or after the input FX? Does it depend on EXT SOURCE
  (`InputVolume`)? Quick test without new code: set ROUTING to ExtIn in INPUT SETTING, open the
  tuner, play with pads running, with an input FX on and off, with EXT SOURCE off.
- A signal before the input FX and the gain isn't offered by any known parameter.

## Open questions

- The meaning of BMC→i.MX words 1–7, and of transmit lines 0–2.
- Which code sets the recorder's source word, and when `0x82E011A8` is set (resampling?).
- Which setting the option list `ExtIn / LineOut` (`0x802449E4`, next to `Mix / ExtIn`) belongs to.
- The consumer at `0x833B7004` / `FUN_80003518` of the transmit block.
