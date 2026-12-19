/* Every address in Roland's firmware that the payload uses, with its value in v5.52.

   imports.S puts them in a table at the start of the payload (0x83FC0000), each word with its
   own symbol imp_<name>. The payload reads addresses only from there, so the web patcher can
   write the addresses it finds in another firmware version into the table and leave the rest
   of the payload as built (docs/app1/topics/web-patcher.md). make_image.py checks that no other
   payload code holds a Roland address.

   Names as in app1/tools/symbols.txt (and symbols_tallfree.txt); <global>_<field> for a field,
   <function>_cont for where a trampoline in hooks.S continues. Code addresses keep the Thumb
   bit. The order is the table's: new entries go at the end. */
#ifndef IMPORTS_H
#define IMPORTS_H

#define ROLAND_IMPORTS(X) \
    /* memory */ \
    X(operator_new,                 0x800D8B15) \
    X(operator_delete,              0x800E2CA9) \
    /* pages and the screen (page.c) */ \
    X(XPage_ctor,                   0x800CE1D1) \
    X(vt_XPage,                     0x80223AE8) /* slot 0; header (offset, RTTI) 8 bytes before */ \
    X(Page93_Handle,                0x80064751) \
    X(UI_RequestPage,               0x800DA599) \
    X(UI_RequestPage_one,           0x800DA5A1) /* inside it, after 'cmp r0, #1; bne': the top screen */ \
    X(UI_RequestPage_other,         0x800DA5B1) /* where that bne goes: any other page */ \
    X(UI_DispatchMessage_cont,      0x8003B539) /* after its first 3 instructions (hook_ui_message) */ \
    X(UI_RequestBack,               0x800D1389) \
    X(UI_RequestRebuild,            0x800C15B9) \
    X(UI_SetTickInterval,           0x800C7DA1) \
    X(UI_UserActivity,              0x800D4961) \
    X(UI_GetCurrentPage,            0x800D6381) \
    X(g_page_request_seen,          0x8024587E) \
    X(g_redraw_flags,               0x802496F0) \
    X(Ctx_Begin,                    0x800CE789) \
    X(Ctx_End,                      0x800CE759) \
    X(Ctx_SetInk,                   0x800CE781) \
    X(Ctx_SetColors,                0x800D8019) /* (ctx, fg, bg): text uses these, not the ink */ \
    X(Ctx_SetFont,                  0x800D80D9) \
    X(Ctx_FillRect,                 0x800CE511) \
    X(Ctx_FrameRect,                0x800CE549) \
    X(DrawText,                     0x800D80E1) \
    X(DrawTextCentred,              0x800D4FA1) \
    X(Ctx_DrawTextRight,            0x800CE5B9) \
    X(Popup_Show,                   0x800D3FF1) \
    X(g_busfx_item,                 0x805925A0) /* the "BUS FX 1/2" display item on the page, 0 = none */ \
    X(g_popup,                      0x805922AC) /* the pop-up on screen: +8 its time left in ms (> 0: showing, -1: none) */ \
    X(Page_PopupTime,               0x800C22C1) \
    X(Key_IsHeld,                   0x800D9F21) \
    /* parameters and pads */ \
    X(g_param_store,                0x82E009D0) \
    X(g_param_store_chrom_offset,   0x82E009FC) \
    X(g_param_store_chrom_scale,    0x82E00AE8) \
    X(g_param_store_chrom_root,     0x82E00AEC) \
    X(Param_Get,                    0x800DDA39) \
    X(Param_Set,                    0x800DED19) \
    X(g_pad_store,                  0x82E2CD08) /* 0xAC bytes per pad */ \
    X(PadStore_Get,                 0x800DC6B9) \
    X(PadStore_Set,                 0x800DA721) \
    X(g_pick_store,                 0x82E01144) \
    X(PickStore_Get,                0x800D94D9) \
    X(PickStore_Set,                0x800DD0C1) /* (store, id, value, index) */ \
    X(SampleInfo_ForPad,            0x800D8999) \
    /* chromatic mode (chrom.c, inkey.c, hooks.S) */ \
    X(ChromPage_OnKey,              0x801120D9) \
    X(ChromPage_OnPadDown,          0x80111B39) \
    X(ChromPage_BuildLayout,        0x80111DF9) \
    X(ChromPage_Draw,               0x80073891) /* vtable slot 0xC8: XPage's empty one */ \
    X(ChromPage_Update,             0x80111F99) /* slot 0xCC: pad cells, title, BANK PAD */ \
    X(XPage_Tick,                   0x800735B1) /* slot 0x5C (message 8): 0xD0(50), then the items */ \
    X(g_chrom_semis_trigger,        0x801AA0A0) \
    X(g_chrom_semis_pitch,          0x801AA0E0) \
    X(g_chrom_semis_page,           0x801AA120) \
    X(g_chrom_semis_lights,         0x80028F64) \
    X(Pad_Trigger_pitch_calls_lo,   0x800D73D0) /* return addresses of its Voice_SetParam calls */ \
    X(Pad_Trigger_pitch_calls_hi,   0x800D745B) \
    /* voices and time stretch (chrom.c, vari.c, tsx.c, hooks.S) */ \
    X(g_voice_slots,                0x202AE1A0) /* 32 slots of 0x58 bytes */ \
    X(g_stretch_state,              0x2023F000) /* StretchState per voice, 0x328 bytes each (OCRAM) */ \
    X(Voice_Release,                0x800D5E79) \
    X(Voice_SetParam,               0x800A2C99) \
    X(Voice_SetParam_cont,          0x800A2CA1) /* after the 8 bytes chrom-voices replaces */ \
    X(Stretch_Init,                 0x800259E1) \
    X(Resampler_Stereo,             0x000140C5) \
    X(Resampler_Mono,               0x0001409B) \
    X(g_render_out_0,               0x20245500) /* Voice_RenderSetup's two output buffer sets */ \
    X(g_render_scratch_0,           0x20249500) /* and the conversion buffers of each */ \
    X(g_render_out_1,               0x2024D500) \
    X(g_render_scratch_1,           0x20251500) \
    /* tuner (tuner.c, pitch.c, hooks.S) */ \
    X(TopScreen_KeyDown,            0x801839B9) \
    X(g_bank_key_index,             0x8059259A) \
    X(g_bank_key_last,              0x8059259B) \
    X(g_bank_f_to_j,                0x805925B8) \
    X(ExtSource_Toggle,             0x80134A99) \
    X(Audio_RxHandler_cont,         0x0001CA8F) /* after the 14 bytes tuner replaces */ \
    X(g_audio_rx_buf,               0x20008000) \
    X(g_rx_force_word1,             0x82E011A8) \
    X(g_rec_ctrl_source,            0x82E0E974) \
    X(g_sys_time_ms,                0x202BCF20) \
    /* CPU meter (meter.c) */ \
    X(PanelTask_OnEvent,            0x80072CF1) \
    X(g_icon_draw_ctx,              0x80591B48) \
    /* the Jam Tricks version next to Roland's on two info screens (hooks.S) */ \
    X(g_app1_version,               0x802E7620) /* char *: "5.52" */ \
    X(g_app1_build,                 0x802E6050) /* char *: the build hash */ \
    X(VersionText_cont,             0x8014B14D) \
    X(App1Line_cont,                0x800F7437) \
    /* chromatic mode, continued (inkey.c) */ \
    X(g_chrom_semis_record,         0x80050EE0) /* the pad event handler's copy: notes sent to MIDI and patterns */ \
    X(Pad_Trigger_cont,             0x800D63D1) /* after the 8 bytes chrom-voices replaces */ \
    /* sample info on the main screen (sampleinfo.c, hooks.S) */ \
    X(PadName_Get,                  0x80184CC1) /* (bank * 16 + pad): the name, or "EMPTY" */ \
    X(TopBpm_cont,                  0x8014AA9D) /* after the bl sample-info replaces */ \
    /* CTRL 1-3 on the main screen (sampleinfo.c) */ \
    X(TopScreen_Knob,               0x80183C49) /* vt_TopScreen slot 0xE4 */ \
    X(Page_HasEfxEdit,              0x800CE421) /* (page): an effect edit item is open on it */ \
    X(Knob_ToEffect,                0x800CC031) /* (page, knob 1..3, value): the effect on the bus */ \
    X(EfxEdit_OpenOn,               0x800BD801) /* (page, 1): put the effect display on the page */ \
    X(Efx_Get,                      0x800DA011) /* (g_efx, id, bus) */ \
    X(g_efx,                        0x82DFEED0) \
    X(g_efx_mfx_shown,              0x802459D0) /* int per bus: MFX's effect when it was last turned on */ \
    X(g_current_page,               0x80245880) /* u16 */ \
    X(PadParam_CopyToLinked,        0x80098461) /* (page, id, value, pad): PAD LINK copies */ \
    X(Panel_RequestRedraw,          0x800D0019) \
    /* Vamp (vamp.c) */ \
    X(Page_HandlePad,               0x800C7DB9) /* (page, down, pad, velocity): the pads of most pages */ \
    X(TopScreen_HandleKey,          0x800C9789) /* (page, down, key) */ \
    X(TopScreen_KeyUp,              0x80183461) /* slot 0x1C: (page, key); passes HOLD, EXT SOURCE, REVERSE, ROLL, REMAIN, effects, VALUE, SHIFT */ \
    X(SeqClock_Tick_cont,           0x80004F79) /* after the 8 bytes vamp replaces */ \
    X(Pad_PlayCurrent,              0x80047151) /* (0xA0, velocity): SUB PAD plays the current pad */ \
    X(PadEvent_SubPad_cont,         0x80050EA5) /* PadEvent_Handle after SUB PAD's call of it */ \
    X(PadEvent_Play4_cont,          0x80050CC5) /* PadEvent_Handle after its type-4 call of it */ \
    X(BankLights_cont,              0x8002A7D3) /* BankLights after the 10 bytes vamp replaces */ \
    X(Key_Light,                    0x800D4911) /* (key, mode, level): a button LED, sent if changed */ \
    X(ChromPage_Knob,               0x80112969) /* chromatic page slot 0xE4 (page, knob, value): the effects */ \
    X(Param_GetRange,               0x800D35F1) /* (store, id, &min, &max, index) */ \
    X(Param_Step,                   0x800CC8B9) /* (store, id, delta, 0, index): what the VALUE wheel does */ \
    X(Page_WantRedraw,              0x800CC299) /* sets the flag the chromatic page's wheel code sets */ \
    X(Voice_PushParam,              0x800D7A81) /* (unused, pad, id, value): every chromatic voice of the pad */ \
    X(g_seq_state,                  0x80592244) \
    X(NoteCapture_cont,             0x800BD5A9) /* after the 8 bytes vamp replaces */ \
    X(SmplTask_OnEvent,             0x80194739) /* SMPL_TASK vtable slot 0x20: pads, pattern notes, ... */ \
    X(g_smpl_task,                  0x202ACD00) \
    X(Task_SetBits,                 0x800C2639) /* (task, bits): wakes a task, also from interrupts */ \
    X(Note_Play,                    0x80067A69) /* (type, pad, velocity, note byte), as patterns do */ \
    X(ChromMode_ForPad,             0x800226E1) /* (pad): 0 MONO, 1 LEGATO, 2 POLY */

#define IMPORTS_MAGIC 0x31504D49        /* "IMP1": then the entry count, then the entries */

#ifndef __ASSEMBLER__
#include <stdint.h>

#define IMPORT_DECLARE(name, addr) extern const uint32_t imp_##name;
ROLAND_IMPORTS(IMPORT_DECLARE)
#undef IMPORT_DECLARE

/* A Roland function or variable, e.g. ((int (*)(int))IMP(Key_IsHeld)) */
#define IMP(name) (imp_##name)
#endif

#endif
