/* Entry points Roland's code jumps to. make_image.py points vtable words and one switch
   entry at these symbols (see the PATCHES list there). */
#include "imports.h"
#include "ram.h"

        .syntax unified
        .thumb
        .text

/* The chromatic page's key and pad-down hooks are in chrom.c. */

/* Rebuild the tables first, then tail-call Roland's method (its import, imports.h) with all
   registers (and any stack arguments) untouched. Used for the layout build (slot 0x118). */
        .macro  update_then name, original
        .global \name
        .thumb_func
\name:
        push    {r0-r3, r12, lr}            @ six words: stack stays 8-byte aligned
        bl      inkey_update
        pop     {r0-r3, r12, lr}
        ldr     r12, =\original
        ldr.w   pc, [r12]
        .endm

        update_then hook_chrom_build, imp_ChromPage_BuildLayout  @ the page's layout build

/* Param_GetRange case for 0x9B (chromatic pitch range), reached through the switch entry
   and the jump at 0x800ED544. Same registers as Roland's case: r5 = &min, r4 = &max, and
   {r4, r5, r6, lr} are on the stack. */
        .global range_chrom_24
        .thumb_func
range_chrom_24:
        mvn     r0, #23                     @ -24
        str     r0, [r5]
        movs    r0, #24
        str     r0, [r4]
        pop     {r4, r5, r6, pc}

        .ltorg

/* Param_GetRange case for 0xC0 (the chromatic offset), reached through the jump at its case
   code 0x800D39E4: Roland's -8, and a maximum that depends on the scale (inkey.c). Registers
   as in Roland's cases: r5 = &min, r4 = &max, {r4, r5, r6, lr} on the stack. */
        .global range_chrom_offset
        .thumb_func
range_chrom_offset:
        mvn     r0, #7                      @ -8
        str     r0, [r5]
        bl      chrom_offset_max
        str     r0, [r4]
        pop     {r4, r5, r6, pc}

/* Param_GetRange case for 0xF6 (VARI: Off/Backing/Ensemble + our mode 3), reached through
   the switch entry and the jump at 0x800D5784. Registers as in Roland's cases: r5 = &min,
   r4 = &max, {r4, r5, r6, lr} on the stack. */
        .global range_vari4
        .thumb_func
range_vari4:
        movs    r0, #0
        str     r0, [r5]
        movs    r0, #3
        str     r0, [r4]
        pop     {r4, r5, r6, pc}

/* The kernel's idle function (ITCM 0xE2D0, called by the dispatcher in PendSV while no task
   is ready), redirected here by the cpu-meter patch. Does what Roland's does (BASEPRI 0xF0,
   dsb, wfi, BASEPRI back to 0x60) and adds the time asleep to IDLE_ACC (meter.c).
   Handler mode: integer registers only. */
        .global hook_idle
        .thumb_func
hook_idle:
        push    {r4, lr}
        bl      meter_now
        mov     r4, r0
        movs    r0, #0xF0
        msr     basepri, r0
        dsb
        wfi
        movs    r0, #0x60
        msr     basepri, r0
        bl      meter_now
        subs    r0, r0, r4
        ldr     r1, =METER_RAM              @ IDLE_ACC (meter.c)
        ldr     r2, [r1]
        add     r2, r2, r0
        str     r2, [r1]
        pop     {r4, pc}

        .ltorg

/* Roland's Voice_SetParam (0x800A2C98), whose first 8 bytes the chrom-voices patch replaced
   with a jump to hook_voice_set_param: run those four instructions here, then continue at
   0x800A2CA0 ('it eq; popeq', so the flags of the cmp must survive: ldr doesn't change them). */
        .global voice_set_param_orig
        .thumb_func
voice_set_param_orig:
        push    {r4, r5, r7, lr}
        mov     r5, r0
        ldr     r0, [r0]
        cmp     r0, #0
        ldr     r12, =imp_Voice_SetParam_cont   @ r12 is free here (AAPCS: may change at a call)
        ldr.w   pc, [r12]

        .ltorg

/* Roland's Pad_Trigger (0x800D63C8), whose first 8 bytes ('push.w {r4-r11, lr};
   sub.w sp, sp, #0x22c') the chrom-voices patch replaced with a jump here: first the voice
   limit and the pattern note's mode bit (chrom.c chrom_limit_trigger(type, pad, &note byte)),
   then those two instructions,
   then Roland's code from 0x800D63D0 with every register and stack argument as it came.
   Arguments: r0 ctx, r1 type, r2 pad, r3, then on the stack: [sp] 5th, [sp+4] the note byte
   (6th, which Roland reads as [sp, #0x254] after its push and sub), [sp+8] 7th. */
        .global hook_pad_trigger
        .thumb_func
hook_pad_trigger:
        push    {r0-r3, r12, lr}            @ six words: stack stays 8-byte aligned
        mov     r0, r1                      @ type
        mov     r1, r2                      @ pad
        add     r2, sp, #28                 @ &note byte: 24 bytes pushed + 4 (may be rewritten)
        bl      chrom_limit_trigger
        pop     {r0-r3, r12, lr}
        push.w  {r4, r5, r6, r7, r8, r9, r10, r11, lr}
        sub.w   sp, sp, #0x22c
        ldr     r12, =imp_Pad_Trigger_cont  @ r12 is free here (AAPCS: may change at a call)
        ldr.w   pc, [r12]

        .ltorg

/* Roland's Audio_RxHandler (ITCM 0x1CA80), whose first 14 bytes the tuner patch replaced with
   a jump to hook_audio_rx (pitch.c): do what they did here, then continue at 0x1CA8E. The last
   two built r0 = g_param_store with movw/movt; that address differs between releases, so it
   comes from the import table. */
        .global audio_rx_orig
        .thumb_func
audio_rx_orig:
        push    {r4, r5, r6, r7, lr}
        sub     sp, #4
        mov     r4, r0
        ldr     r0, =imp_g_param_store
        ldr     r0, [r0]
        ldr     r12, =imp_Audio_RxHandler_cont  @ r12 is free here, as above
        ldr.w   pc, [r12]

        .ltorg

/* The main screen's BPM (FUN_8014A740, patch "sample-info"): its 'bl Ctx_DrawTextRight' at
   0x8014AA98 became 'ldr.w pc, [pc, #0x418]', which loads this address from the padding word
   0x8014AEB4. Same arguments (r0 ctx, r1 x, r2 y, r3 the BPM text) plus r9, which holds the
   item there, as the fifth: sampleinfo_draw (sampleinfo.c) draws instead. Then on at
   0x8014AA9C, where the bl would have returned; r0-r3, r12 and lr are free there as after
   any call. The stack stays 8-byte aligned. */
        .global hook_top_bpm
        .thumb_func
hook_top_bpm:
        str     r9, [sp, #-8]!
        bl      sampleinfo_draw
        add     sp, #8
        ldr     r12, =imp_TopBpm_cont
        ldr.w   pc, [r12]

        .ltorg

/* Roland's SeqClock_Tick (0x80004F70), called by the audio interrupt every 64 frames; the vamp
   patch replaced its first 8 bytes ('push {r4-r7, lr}; sub sp, #4; movw r4, #0x2244') with a jump
   here. First our clock (vamp.c), then those, then on at 0x80004F78. The movw is the low half of
   g_seq_state, whose movt follows there, so the whole address from the import table does. */
        .global hook_seq_clock
        .thumb_func
hook_seq_clock:
        push    {r3, lr}
        bl      vamp_clock
        pop     {r3, lr}
        push    {r4, r5, r6, r7, lr}
        sub     sp, #4
        ldr     r4, =imp_g_seq_state
        ldr     r4, [r4]
        ldr     r12, =imp_SeqClock_Tick_cont
        ldr.w   pc, [r12]

/* Roland's note capture (0x800BD5A0, r0 = note event), called in SMPL_TASK for every pad press and
   release; the vamp patch replaced its first 8 bytes ('push.w {r4-r8, lr}; sub sp, #8;
   ldrb r5, [r0, #1]') with a jump here. */
        .global hook_note_capture
        .thumb_func
hook_note_capture:
        push    {r0-r3, r12, lr}            @ six words: stack stays 8-byte aligned
        bl      vamp_capture
        pop     {r0-r3, r12, lr}
        push.w  {r4, r5, r6, r7, r8, lr}
        sub     sp, #8
        ldrb    r5, [r0, #1]
        ldr     r12, =imp_NoteCapture_cont
        ldr.w   pc, [r12]

/* SUB PAD in PadEvent_Handle (event type 0x19, SMPL_TASK): Roland plays the current pad with
   'movs r0, #0xa0; mov r1, r5; bl Pad_PlayCurrent' (0x80050E9C, r5 = velocity, 0 = release). The vamp
   patch replaced those 8 bytes with a jump here. vamp_sub_pad (vamp.c) returns 1 when it took the
   press as a rest (ONCE + RESTS while listening): then nothing sounds. On at 0x80050EA4 either way,
   which only branches, and r0-r3 were the call's to clobber. */
        .global hook_sub_pad
        .thumb_func
hook_sub_pad:
        mov     r0, r5
        bl      vamp_sub_pad
        cbnz    r0, 1f
        movs    r0, #0xa0
        mov     r1, r5
        ldr     r3, =imp_Pad_PlayCurrent
        ldr     r3, [r3]
        blx     r3
1:      ldr     r12, =imp_PadEvent_SubPad_cont
        ldr.w   pc, [r12]

/* The other call in PadEvent_Handle, for event type 4 (how SUB PAD comes in normal play: pad 0xA0;
   other pads come here too): 'mov r0, r4; mov r1, r5; bl Pad_PlayCurrent' at 0x80050CBC, r4 = pad,
   r5 = velocity. Replaced by a jump here; SUB PAD goes through vamp_sub_pad as above. On at
   0x80050CC4. */
        .global hook_sub_pad4
        .thumb_func
hook_sub_pad4:
        cmp     r4, #0xa0
        bne     2f
        mov     r0, r5
        bl      vamp_sub_pad
        cbnz    r0, 1f
2:      mov     r0, r4
        mov     r1, r5
        ldr     r3, =imp_Pad_PlayCurrent
        ldr     r3, [r3]
        blx     r3
1:      ldr     r12, =imp_PadEvent_Play4_cont
        ldr.w   pc, [r12]

        .ltorg

/* UI_RequestPage (0x800DA598), patch vamp: its first 8 bytes ('push {r4, lr}; mov r4, r0;
   cmp r0, #1; bne') replaced by a jump here. vamp_page_request (vamp.c) may turn a request for the
   top screen into one for Vamp's page; then Roland's code goes on as the bne would have. */
/* UI_DispatchMessage (0x8003B530, every key, encoder, knob message, before any page): its first
   8 bytes ('ldrsh.w r1, [r0]; subs r1, #5; cmp r1, #0x20') replaced by a jump here. vamp_ui_message
   (vamp.c) returns 1 for a key Vamp turns off on Roland's pages; then the message goes nowhere. */
        .global hook_ui_message
        .thumb_func
hook_ui_message:
        push    {r0, lr}
        bl      vamp_ui_message
        mov     r1, r0
        pop     {r0, lr}
        cbz     r1, 1f
        movs    r0, #0
        bx      lr
1:      ldrsh.w r1, [r0]
        subs    r1, #5
        cmp     r1, #0x20
        ldr     r12, =imp_UI_DispatchMessage_cont
        ldr.w   pc, [r12]

        .ltorg

        .global hook_request_page
        .thumb_func
hook_request_page:
        push    {r1, r2, r3, lr}
        bl      vamp_page_request
        pop     {r1, r2, r3, lr}
        push    {r4, lr}
        mov     r4, r0
        cmp     r0, #1
        bne     1f
        ldr     r12, =imp_UI_RequestPage_one
        ldr.w   pc, [r12]
1:      ldr     r12, =imp_UI_RequestPage_other
        ldr.w   pc, [r12]

        .ltorg

/* Roland's BankLights (0x8002A7C8): the five BANK LEDs from the bank and the page, run when bit 3
   of g_redraw_flags is set. The vamp patch replaced its first 10 bytes ('push.w {r4-r11, lr};
   sub sp, #0x14; movw r7, #0x8a24') with a jump here. Roland's lights first, then vamp_bank_lights
   (vamp.c) puts the tracks on them while Vamp's page shows. */
        .global hook_bank_lights
        .thumb_func
hook_bank_lights:
        push    {r4, lr}
        bl      bank_lights_roland
        bl      vamp_bank_lights
        pop     {r4, pc}

        .thumb_func
bank_lights_roland:                         @ the replaced instructions, then on at 0x8002A7D2
        push.w  {r4, r5, r6, r7, r8, r9, r10, r11, lr}
        sub     sp, #0x14
        movw    r7, #0x8a24
        ldr     r12, =imp_BankLights_cont
        ldr.w   pc, [r12]

        .ltorg

/* Vamp's two words that must be 0 at power-on. ram.h's blocks keep garbage then; the payload is
   copied from flash at every boot, so these are fresh. */
        .align  2
        .global vamp_on, vamp_ready
vamp_on:                                    @ 1 while Vamp is open
        .word   0
vamp_ready:                                 @ 1 once its state has been set up
        .word   0

/* The Jam Tricks version after Roland's wherever the firmware shows it, as in
   "Version: 5.52+jt1.0" (short to fit the screen). Roland's own string stays as it is: the first four
   characters also go out over MIDI and USB (SysEx reply, FUN_80115db8 and FUN_800f6f80).
   Both formats were loaded with 'adr', which can't reach us, so each site jumps here instead
   and continues after the replaced instructions with the same registers. JAM_TRICKS_VERSION
   comes from make_image.py. */

/* FUN_8014b120 draws "Version: %s": replaces 'movw r0; mov r5, sp; movt r0; adr r1, fmt;
   ldr r2, [r0]' at 0x8014B13E and continues at 0x8014B14C (mov r0, r5; bl sprintf). */
        .global hook_version_text
        .thumb_func
hook_version_text:
        mov     r5, sp
        ldr     r1, =version_text_fmt
        ldr     r2, =imp_g_app1_version
        ldr     r2, [r2]                    @ &g_app1_version
        ldr     r2, [r2]                    @ "5.52"
        ldr     r12, =imp_VersionText_cont
        ldr.w   pc, [r12]

/* FUN_800f72d8's info screen line "APP1: %s (%s)": replaces the instructions from 0x800F7416
   that load both strings, the format and the two arguments; continues at 0x800F7436 (bl). */
        .global hook_app1_line
        .thumb_func
hook_app1_line:
        ldr     r1, =imp_g_app1_version
        ldr     r1, [r1]
        ldr     r1, [r1]                    @ "5.52"
        ldr     r7, =imp_g_app1_build
        ldr     r7, [r7]
        ldr     r7, [r7]                    @ the build hash
        ldr     r0, [r6]
        ldr     r3, =app1_line_fmt
        str     r1, [sp]
        movs    r1, #1
        movs    r2, #3
        str     r7, [sp, #4]
        ldr     r12, =imp_App1Line_cont
        ldr.w   pc, [r12]

        .ltorg

        .section .rodata.str.version, "a"
        .global version_text_fmt, app1_line_fmt
version_text_fmt:
        .ascii  "Version: %s+jt", JAM_TRICKS_VERSION
        .byte   0
app1_line_fmt:
        .ascii  "APP1: %s+jt", JAM_TRICKS_VERSION, " (%s)"
        .byte   0
