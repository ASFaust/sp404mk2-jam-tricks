/* Vamp, the note looper (docs/app1/topics/vamp.md): how it is tied into the firmware, its page and
 * its keys. Patch "vamp"; BANK B + BANK C opens it (combo.c). The loop itself is vamp_engine.c,
 * finding it vamp_find.c; vamp_state.h says which task runs what.
 * CTRL 1-3: METER (an empty track) or SWING, REC (SINGLE / CHORD) and QUANT; with SHIFT held, GRID
 * on CTRL 1. The effect buttons put Roland's effect display on the page; until EXIT the knobs are its own.
 * On the page the pads and the bank buttons work as on the top screen. SHIFT + pad 4 opens Roland's
 * chromatic page, where the loop goes on and DEL, COPY and REC work too; its EXIT comes back here.
 */
#include <stdint.h>

#include "imports.h"
#include "page.h"
#include "ram.h"
#include "vamp_splash.h"
#include "vamp_state.h"

#define UI_RequestPage ((void (*)(int))IMP(UI_RequestPage))
#define UI_GetCurrentPage ((int (*)(void))IMP(UI_GetCurrentPage))
#define Key_IsHeld ((int (*)(int))IMP(Key_IsHeld))
#define TopScreen_KeyDown ((int (*)(void *, int))IMP(TopScreen_KeyDown))
#define TopScreen_KeyUp ((int (*)(void *, int))IMP(TopScreen_KeyUp))
#define Page_HandlePad ((int (*)(void *, int, int, int))IMP(Page_HandlePad))
#define TopScreen_HandleKey ((int (*)(void *, int, int))IMP(TopScreen_HandleKey))
#define PickStore_Get ((int (*)(void *, int, int))IMP(PickStore_Get))
#define PICK_STORE ((void *)IMP(g_pick_store))
#define PickStore_Set ((void (*)(void *, int, int, int))IMP(PickStore_Set))
#define PICK_LIGHTS 0x32                /* the pad lights' mode: 1 top screen, 0x1E chromatic (emulator) */
#define LIGHTS_TOP 1
#define LIGHTS_CHROMATIC 0x1E
#define SHOW_TRANSPOSE 0
#define SHOW_ROOT 1
#define Page_HasEfxEdit ((int (*)(void *))IMP(Page_HasEfxEdit))
#define Ctx_Begin ((void (*)(cpage_ctx *))IMP(Ctx_Begin))      /* saves the surface state */
#define Ctx_End ((void (*)(cpage_ctx *))IMP(Ctx_End))
#define EfxEdit_OpenOn ((void (*)(void *, int))IMP(EfxEdit_OpenOn))
#define Knob_ToEffect ((int (*)(void *, int, int))IMP(Knob_ToEffect))
#define Efx_Get ((int (*)(void *, int, int))IMP(Efx_Get))
#define EFX ((void *)IMP(g_efx))
#define EFX_LIT 0x276                   /* 0, or 1..6: the effect button that is on */
#define EFX_MFX 0x27B                   /* the effect MFX stands for */
#define MFX_SHOWN ((volatile int32_t *)IMP(g_efx_mfx_shown))
#define CURRENT_PAGE (*(volatile uint16_t *)IMP(g_current_page))
#define POPUP_LEFT (*(volatile int32_t *)(IMP(g_popup) + 8))
#define BUSFX_ITEM (*(volatile uint32_t *)IMP(g_busfx_item))
#define REDRAW_FLAGS (*(volatile uint16_t *)IMP(g_redraw_flags))
#define Popup_Show ((void (*)(const char *, uint32_t))IMP(Popup_Show))      /* copies the text */
#define PadStore_Get ((int (*)(void *, int, int))IMP(PadStore_Get))
#define PAD_STORE ((void *)IMP(g_pad_store))    /* value 0: the current bank 0..9 */
#define SmplTask_OnEvent ((int (*)(void *, int))IMP(SmplTask_OnEvent))
#define Task_SetBits ((int (*)(void *, uint32_t))IMP(Task_SetBits))
#define SMPL_TASK ((void *)IMP(g_smpl_task))
#define Note_Play ((void (*)(int, int, int, int))IMP(Note_Play))
#define ChromMode_ForPad ((int (*)(int))IMP(ChromMode_ForPad))

#define PAGE_TOP 1
#define PAGE_CHROMATIC 0x18             /* SHIFT + pad 4 on the top screen */
#define Param_Get ((int (*)(void *, int, int))IMP(Param_Get))
#define Param_Set ((void (*)(void *, int, int, int))IMP(Param_Set))
#define PARAM_STORE ((void *)IMP(g_param_store))
#define P_CHROMATIC 0xBF                /* Chromatic Mode: Roland's pad routine plays pads chromatic */
int chrom_voices_key(void *page, int key);      /* chrom.c */
void chrom_offset_step(int dir);                /* chrom.c */
int chrom_offset_now(void);                     /* chrom.c */
int chrom_scale_next(void);                     /* chrom.c */
int chrom_root_step(int dir);                   /* chrom.c */
int chrom_root_now(void);                       /* chrom.c */
int chrom_scale_now(void);                      /* chrom.c */
void chrom_refresh(void);                       /* chrom.c */
#define PAD_CHROMATIC 3
#define SMPL_BIT_PARAMS 0x20            /* parameter messages: Roland does nothing if there are none */
#define SMPL_EVENT_PARAMS 2             /* the event that bit becomes */
#define POPUP_MS 1000

extern volatile uint32_t vamp_on, vamp_ready;       /* hooks.S: 0 at power-on */

/* Written by vamp_enter before anything reads them */
#define SPLASH (*(volatile uint32_t *)(VAMP_RAM + 0x00))       /* the start screen runs */
#define SPLASH_START (*(volatile int32_t *)(VAMP_RAM + 0x04))  /* our clock when it began */
#define SHOWN (*(volatile uint32_t *)(VAMP_RAM + 0x08))        /* the page has been open */
#define DRAWN (*(volatile uint32_t *)(VAMP_RAM + 0x0C))        /* what the page last showed */
#define KNOB_POS ((volatile uint8_t *)(VAMP_RAM + 0x10))       /* CTRL 1..3: last position taken */
#define KNOB_MS ((volatile uint32_t *)(VAMP_RAM + 0x14))       /* and when */
#define EFFECT_OPENED (*(volatile uint32_t *)(VAMP_RAM + 0x20))        /* its button is still down */
#define CHROM_TITLE (*(volatile uint32_t *)(VAMP_RAM + 0x24))  /* what the chromatic page's title shows */
#define TITLE_NONE 0xFFFFFFFFu          /* nothing of ours drawn yet */
#define SYS_MS (*(volatile uint32_t *)IMP(g_sys_time_ms))

/* ---- audio interrupt ---- */

/* hooks.S hook_seq_clock, every 64 audio frames (1.33 ms) */
void vamp_clock(void)
{
    if (!vamp_on)
        return;
    int32_t now = V->clock + 32;
    V->clock = now;
    if (now & 32)                       /* every 2.67 ms */
        Task_SetBits(SMPL_TASK, SMPL_BIT_PARAMS);
}

/* ---- SMPL_TASK ---- */

#define TYPE_PAD 0                      /* note types of patterns */
#define TYPE_CHROMATIC 0x14
#define CAPTURED_PAD 10                 /* and those the note capture sees */
#define CAPTURED_CHROMATIC 0x0C
#define CAPTURED_MIDI 0x16

void vamp_send(int on, int pad, int note, int vel)
{
    if (note == PLAIN) {
        Note_Play(TYPE_PAD, pad, on ? vel : 0, 0xFF);
        return;
    }
    if (ChromMode_ForPad(pad) < 2)      /* MONO or LEGATO, as the pattern recorder marks it */
        note |= 0x80;
    Note_Play(TYPE_CHROMATIC, pad, on ? vel : 0, note);
}

/* hooks.S hook_note_capture: {number, type, bank group, velocity or 0xFF, 0xFF if pressed, note} */
void vamp_capture(const uint8_t *e)
{
    if (!vamp_on || !vamp_ready || V->cmd_start || V->cmd_stop)
        return;
    int type = e[1], pad = e[0] - 0x2F + 80 * e[2], note = PLAIN;
    if (type == CAPTURED_CHROMATIC || type == CAPTURED_MIDI)
        note = e[5] & 0x7F;
    else if (type != CAPTURED_PAD)
        return;
    if (e[0] < 0x2F || e[0] >= 0x7F || e[2] > 1)    /* SUB PAD and others */
        return;
    int on = e[3] != 0xFF && e[3] != 0;
    if (on && type != CAPTURED_MIDI && Key_IsHeld(KEY_DEL)) {  /* DEL + pad on the chromatic page */
        V->del_alone = 0;
        vamp_delete_key(pad, note);
        return;
    }
    if (!V->paused)                     /* paused: pads just play, nothing goes into the loop */
        vamp_note(V->clock, on, pad, note, on ? e[3] : 0);
}

/* hooks.S hook_bank_lights, after Roland has set the BANK LEDs (panel task). On Vamp's page they are
   the tracks: the selected one full, others with notes half, muted ones blink, empty ones dim.
   Levels and modes from Roland's: 0x1F dim, 0xFF full; mode 1 lit, 2 as for banks F-J. */
#define Key_Light ((void (*)(int, int, int))IMP(Key_Light))
extern const struct cpage vamp_page;
static int chrom_page_ours(void);

/* The pages where SHIFT + BANK picks a track: Vamp's and the chromatic one */
static int tracks_page(void)
{
    return cpage_current() == &vamp_page || chrom_page_ours();
}

/* hooks.S hook_bank_lights, after Roland's: while SHIFT is held, the BANK keys show the tracks
   (SHIFT + BANK picks them); otherwise Roland's sample banks stay. */
void vamp_bank_lights(void)
{
    if (!vamp_on || !vamp_ready || V->cmd_start || V->cmd_stop || !tracks_page()
            || !Key_IsHeld(KEY_SHIFT))
        return;
    for (int k = 0; k < TRACKS; k++) {
        int notes = V->looping && V->tracks[k].n > 0, mode = 0, level = 0x1F;
        if (k == V->track)
            mode = 1, level = 0xFF;
        else if (notes && (V->muted >> k & 1))
            mode = 2, level = 0x60;
        else if (notes)
            mode = 1, level = 0x60;
        Key_Light(KEY_BANK_A + k, mode, level);
    }
}

/* hooks.S hook_sub_pad, SMPL_TASK: SUB PAD pressed (velocity) or released (0). In ONCE + RESTS while
   listening it is a rest: heard for the timing, and the current pad doesn't sound. 1 = taken. */
int vamp_sub_pad(int velocity)
{
    if (!vamp_on || !vamp_ready || V->cmd_start || V->cmd_stop)
        return 0;
    if (!vamp_listening() || V->once != MODE_RESTS || !V->recording || V->paused)
        return 0;
    if (velocity) {
        vamp_note(V->clock, 1, PAD_REST, PLAIN, 1);
        vamp_note(V->clock + TK(0.05f), 0, PAD_REST, PLAIN, 0);
    }
    return 1;
}

/* Vtable slot 0x20 of SMPL_TASK: Roland's handler (pads, pattern notes, ...), then the loop. */
int hook_smpl_event(void *task, int event)
{
    int r = SmplTask_OnEvent(task, event);
    if (!vamp_on)
        return r;
    if (V->cmd_start) {
        if (!vamp_ready) {              /* the first start since power-on: the RAM holds garbage */
            int32_t clock = V->clock;
            volatile uint32_t *w = (volatile uint32_t *)V;
            for (uint32_t i = 0; i < sizeof(struct vamp) / 4; i++)
                w[i] = 0;
            V->clock = clock;
            V->cmd_start = 1;
            vamp_defaults();            /* the settings stay until power-off */
        }
        vamp_reset(vamp_ready != 0);
        vamp_undo_clear();
        vamp_ready = 1;
    }
    if (V->cmd_stop) {
        vamp_reset(1);
        vamp_on = 0;
        return r;
    }
    if (event == SMPL_EVENT_PARAMS)     /* vamp_clock's */
        vamp_tick_engine(V->clock);
    return r;
}

/* ---- panel task ---- */

/* BANK B + BANK C (combo.c). Not .open: that also runs on the way back from another page. */
void vamp_enter(void)
{
    if (!vamp_on)
        V->clock = 0;
    V->cmd_stop = 0;
    V->cmd_start = 1;
    vamp_on = 1;
    SHOWN = 0;
    EFFECT_OPENED = 0;
    DRAWN = 0;
    CHROM_TITLE = TITLE_NONE;
    SPLASH = 1;
    SPLASH_START = V->clock;
    V->sel_on = V->menu = V->sel = V->item = 0;         /* the state isn't cleared at power-on */
    for (int k = 0; k < 3; k++) {
        KNOB_POS[k] = 0xFF;             /* unknown: the first turn counts */
        KNOB_MS[k] = 0;
    }
}

static void bend_tick(void);

/* From hook_panel_event (meter.c), every 10 ms, on every page */
static void del_tick(void);

/* Chromatic Mode off again if Vamp turned it on: the top screen's pads play plain */
static void chrom_end(void)
{
    if (V->chrom_on) {
        V->chrom_on = 0;
        Param_Set(PARAM_STORE, P_CHROMATIC, 0, -1);
        if (PickStore_Get(PICK_STORE, PICK_LIGHTS, 0) == LIGHTS_CHROMATIC)
            PickStore_Set(PICK_STORE, PICK_LIGHTS, LIGHTS_TOP, 0);
    }
}

/* Chromatic on Vamp's page: the pads lit as on Roland's chromatic page (the user). Roland's pad
   lights follow pick 0x32 (FUN_80025EA8: 0x1E = the chromatic colours, scale and root included);
   the chromatic page has it at 0x1E, and Roland's pad routine puts it back to 1 now and then. */
static void chrom_lights(void)
{
    if (V->chrom_on && UI_GetCurrentPage() == CPAGE_HOST_ID && !Page_HasEfxEdit(cpage_object())
            && PickStore_Get(PICK_STORE, PICK_LIGHTS, 0) == LIGHTS_TOP)
        PickStore_Set(PICK_STORE, PICK_LIGHTS, LIGHTS_CHROMATIC, 0);
}

static void offset_tick(void);

void vamp_panel_tick(void)
{
    if (vamp_on && vamp_ready)
        bend_tick();
    if (!vamp_on || !vamp_ready || V->cmd_start || V->cmd_stop)
        return;
    del_tick();
    int lit = Key_IsHeld(KEY_SHIFT) && tracks_page();
    if (lit != V->shift_lit) {          /* SHIFT pressed or let go: Roland redraws the BANK keys, */
        V->shift_lit = (uint8_t)lit;    /* and hook_bank_lights puts the tracks over them or not */
        REDRAW_FLAGS |= 8;
    }
    offset_tick();
    chrom_lights();
    if (V->want_rec != V->recording && V->rec_asked == V->rec_done)
        V->rec_asked++;                 /* the engine toggles REC (off = practice, nothing is kept) */
    if (V->chrom_on)
        chrom_refresh();
    int page = UI_GetCurrentPage();
    if (page != PAGE_TOP)
        SHOWN = 1;
    else if (SHOWN && cpage_requested() == &vamp_page && !cpage_current()) {
        /* Vamp is a mode (vamp-pages.md): the top screen came while it runs, by a way that isn't
           Vamp's EXIT (SHIFT + EXIT on SHIFT + START/END's page 8, found by the fuzz test,
           2026-12-18): back to Vamp's page. Its EXIT closes it by "back", which ends ACTIVE. */
        cpage_open(&vamp_page);
    } else if (SHOWN) {                 /* left, by whatever way */
        V->cmd_stop = 1;
        chrom_end();                    /* Vamp ends, and the chromatic it turned on */
        return;
    }
    vamp_find_poll(V->clock);
}

/* SHIFT + PATTERN SELECT. The engine undoes it; whether there is something left is counted here. */
static const char *undo(void)
{
    if ((uint8_t)(V->undo_asked - V->undo_done) >= V->undo_n)
        return "VAMP: NOTHING TO UNDO";
    V->undo_asked++;
    return "VAMP: UNDO";
}

static char *put(char *p, const char *s)
{
    while (*s)
        *p++ = *s++;
    return p;
}

/* After a clear: the whole page again, and Roland's parts of it (the screen may go back to how Vamp
   began: no loop, no tempo). */
static void redraw_all(void)
{
    DRAWN = 0;
    CHROM_TITLE = TITLE_NONE;
    REDRAW_FLAGS = 0xFFFF;
    cpage_redraw();
}

/* DEL + BANK: that track. A pop-up text is built on the stack: Popup_Show copies it. */
static const char *clear_track(int k, char *buf)
{
    const struct vtrack *tr = &V->tracks[k];
    char *p = put(buf, "VAMP: TRACK ");
    *p++ = (char)('A' + k);
    if (!V->looping || (tr->n == 0 && tr->cells == 1)) {
        *put(p, " IS EMPTY") = 0;
        return buf;
    }
    V->cmd_clear = (uint8_t)(1 + k);
    redraw_all();
    *put(p, " CLEARED") = 0;
    return buf;
}

/* The keys Vamp takes, the same on our page and on the chromatic page. DEL is held, not pressed:
   with BANK it clears that track, with SHIFT (either first) all of them, with a pad that pad's notes
   (vamp_pad, vamp_capture); alone it does nothing. "" = taken, no pop-up. */
static const char *command(int key, char *buf)
{
    if (Key_IsHeld(KEY_DEL) && key != KEY_DEL) {
        V->del_alone = 0;               /* DEL + something: not the listener reset */
        if (key >= KEY_BANK_A && key <= KEY_BANK_E)
            return clear_track(key - KEY_BANK_A, buf);
        if (key == KEY_SHIFT) {
            V->cmd_clear = CLEAR_ALL;
            redraw_all();
            return "VAMP: ALL CLEARED";
        }
        return "";
    }
    if (Key_IsHeld(KEY_SHIFT)) {
        if (key == KEY_DEL) {
            V->cmd_clear = CLEAR_ALL;
            redraw_all();
            return "VAMP: ALL CLEARED";
        }
        if (key == KEY_HOLD) {          /* "PAUSE" on the panel: Vamp's loop, not Roland's */
            if (!V->looping)
                return "VAMP: NO LOOP YET";
            V->pause_asked++;
            redraw_all();
            return V->paused ? "VAMP: PLAY" : "VAMP: PAUSE";
        }
        return key == KEY_PATTERN_SELECT ? undo() : 0;
    }
    switch (key) {
    case KEY_DEL:                       /* alone, let go: the listener reset (del_tick) */
        V->del_alone = 1;
        return "";
    case KEY_COPY:
        if (!V->looping)
            return "VAMP: NO LOOP YET";
        V->double_asked++;
        return 2 * T->cells > MAX_CELLS || 2 * T->n > MAX_NOTES ? "VAMP: LOOP IS FULL" : "VAMP: LOOP x2";
    }
    return 0;
}

/* Roland's pop-up. When it closes, the screen under it is blank until the page draws again, and a
   still page (no loop running, as after a clear) never would: vamp_tick redraws it then. */
static void popup(const char *text, int ms)
{
    Popup_Show(text, ms);
    V->popup_at = V->clock | 1;
}

/* A small message in a box over Vamp's page, which stays under it (TOAST_S); elsewhere Roland's pop-up */
#define TOAST_S 1.0f
static void toast(const char *text)
{
    int i = 0;                          /* a copy: the texts offset_tick makes are on its stack */
    for (; text[i] && i < (int)sizeof V->toast_text - 1; i++)
        V->toast_text[i] = text[i];
    V->toast_text[i] = 0;
    text = V->toast_text;
    if (cpage_current() != &vamp_page) {
        popup(text, POPUP_MS);
        return;
    }
    V->toast = text;
    V->toast_at = V->clock | 1;
    cpage_redraw();
}

static int toast_on(void)
{
    return V->toast_at && (uint32_t)(V->clock - V->toast_at) < (uint32_t)TK(TOAST_S);
}

static void draw_toast(cpage_ctx *ctx)
{
    if (!toast_on() || !V->toast)
        return;
    int x0 = 16, x1 = GFX_W - 17, y0 = 22, y1 = 38;
    gfx_color(ctx, GFX_OFF);
    gfx_fill(ctx, x0, y0, x1, y1);
    gfx_color(ctx, GFX_ON);
    gfx_frame(ctx, x0, y0, x1, y1);
    gfx_font(ctx, FONT_P);
    gfx_text_centred(ctx, GFX_W / 2, y0 + 4, V->toast);
}

/* DEL let go after it was pressed alone: the listener forgets what it heard. Panel tick, both pages. */
static void del_tick(void)
{
    if (!V->del_alone || Key_IsHeld(KEY_DEL))
        return;
    V->del_alone = 0;
    V->forget_asked++;
    toast("LISTENER RESET");
}

static void show(const char *text, int own_page)
{
    if (text && *text)
        popup(own_page ? text + 6 : text, POPUP_MS);       /* without "VAMP: " on our page */
}

/* ---- the chromatic page in Vamp: the VALUE wheel bends (an encoder: no jump), CTRL 1 scrolls ----
   A proposal: 25 cents a detent, up to 2 semitones either way; the bend holds while the wheel
   turns and glides back to 0 (25 cents per 10 ms) once it has rested BEND_HOLD. */
#define BEND_STEP 25
#define BEND_MAX 200
#define BEND_HOLD 0.3f
void chrom_bend_push(int cents);                /* chrom.c */

static int chrom_page_ours(void)
{
    return vamp_on && vamp_ready && !V->cmd_start && !V->cmd_stop && CURRENT_PAGE == PAGE_CHROMATIC;
}

static void bend_to(int cents)
{
    V->bend = (int16_t)(cents < -BEND_MAX ? -BEND_MAX : cents > BEND_MAX ? BEND_MAX : cents);
    chrom_bend_push(V->bend);
}

int vamp_bend(void)                             /* chrom.c hook_voice_set_param, for a new note */
{
    return vamp_on && vamp_ready ? V->bend : 0;
}

/* chrom.c hook_chrom_knob: CTRL 1-3 are Vamp's while it runs (the effects stay on an open
   effect display) */
int vamp_chrom_knob(void *page)
{
    return chrom_page_ours() && !Page_HasEfxEdit(page);
}

static void bend_tick(void)                     /* every 10 ms, vamp_panel_tick */
{
    if (!V->bend)
        return;
    if (!chrom_page_ours()) {
        bend_to(0);
        return;
    }
    if ((uint32_t)(V->clock - V->bend_at) < (uint32_t)TK(BEND_HOLD))
        return;
    bend_to(V->bend > 0 ? (V->bend > BEND_STEP ? V->bend - BEND_STEP : 0)
                        : (V->bend < -BEND_STEP ? V->bend + BEND_STEP : 0));
}

static const char *track_key(int k);

/* From hook_chrom_on_key (chrom.c); 1 = the key was for us */
int vamp_chrom_key(int key)
{
    if (!vamp_on || !vamp_ready)
        return 0;
    if (key >= KEY_BANK_A && key <= KEY_BANK_E && Key_IsHeld(KEY_SHIFT) && !Key_IsHeld(KEY_DEL)
            && chrom_page_ours()) {     /* SHIFT + BANK: a track, as on Vamp's page */
        show(track_key(key - KEY_BANK_A), 0);
        return 1;
    }
    if ((key == KEY_WHEEL_UP || key == KEY_WHEEL_DOWN) && chrom_page_ours() && !Key_IsHeld(KEY_SHIFT)
            && !Key_IsHeld(KEY_REMAIN) && !Key_IsHeld(KEY_ROLL)) {       /* SHIFT, ROLL, REMAIN: Roland's */
        V->bend_at = V->clock;
        bend_to(V->bend + (key == KEY_WHEEL_UP ? BEND_STEP : -BEND_STEP));
        return 1;
    }
    char buf[24];
    const char *text = command(key, buf);
    show(text, 0);
    return text != 0;
}

/* The start screen, in ms since it began: the jaw slams down, the screen shakes, the letters
   appear, two drops fall from the fang, and the bite drops away from the page behind it. */
enum { T_SLAM = 240, T_LETTERS = 440, T_LETTER = 80, T_DROP_1 = 860, T_DROP_2 = 1300, T_LEAVE = 1750,
       T_END = 1960 };

static void runs(cpage_ctx *ctx, const uint8_t (*r)[3], int n, int dy, int rows, int x_end)
{
    int top = r[0][0];
    for (int i = 0; i < n; i++) {
        int y = r[i][0] + dy;
        if (y >= 0 && y < GFX_H && r[i][0] < top + rows && r[i][1] < x_end)
            gfx_fill(ctx, r[i][1], y, r[i][2], y);
    }
}
#define RUNS(ctx, part, dy, rows, x_end) runs(ctx, part, (int)(sizeof part / 3), dy, rows, x_end)

static void splash_drop_draw(cpage_ctx *ctx, int t, int dy)
{
    if (t < 0)
        return;
    if (t < 240)                        /* it grows */
        RUNS(ctx, splash_drop, dy, 1 + t / 40, GFX_W);
    else                                /* and falls */
        RUNS(ctx, splash_drop, dy + (t - 240) * (t - 240) / 1600 + 1, GFX_H, GFX_W);
}

static void splash_draw(cpage_ctx *ctx, int t)
{
    static const int8_t shake[5] = {4, -3, 2, -1, 0};
    int dy = 0;
    if (t < T_SLAM)
        dy = t * t * 60 / (T_SLAM * T_SLAM) - 60;
    else if (t < T_SLAM + 5 * 40)
        dy = shake[(t - T_SLAM) / 40];
    else if (t >= T_LEAVE) {
        dy = (t - T_LEAVE) * (t - T_LEAVE) * 64 / ((T_END - T_LEAVE) * (T_END - T_LEAVE));
        gfx_color(ctx, GFX_OFF);        /* the page is already drawn: cover what isn't free yet */
        gfx_fill(ctx, 0, dy > GFX_H - 1 ? GFX_H - 1 : dy, GFX_W - 1, GFX_H - 1);
        gfx_color(ctx, GFX_ON);
    }
    RUNS(ctx, splash_jaw, dy, GFX_H, GFX_W);
    if (t >= T_LETTERS)
        RUNS(ctx, splash_word, dy, GFX_H, 39 + 13 * (1 + (t - T_LETTERS) / T_LETTER));
    splash_drop_draw(ctx, t < T_DROP_2 ? t - T_DROP_1 : t - T_DROP_2, dy);
}

static int splash_ms(void)
{
    return SPLASH ? (int)((uint32_t)(V->clock - SPLASH_START) / (TK_PER_S / 1000)) : T_END;
}

static void splash_end(void)            /* anything you touch does this too */
{
    SPLASH = 0;
    cpage_redraw();
}

#define HIT_STEP (TK_PER_S / 16)        /* time per pixel of the listening screen: 8 s in all */

static void vamp_tick(int ms)
{
    (void)ms;
    if (SPLASH) {
        if (splash_ms() >= T_END)
            SPLASH = 0;
        cpage_redraw();
        return;
    }
    /* Draw only when something changed: the loop's parts, the pass, 1/64 of it, the settings. */
    if (!vamp_ready || V->cmd_start)
        return;
    if (V->popup_at && (uint32_t)(V->clock - V->popup_at) > (uint32_t)TK((POPUP_MS + 100) / 1000.0f)) {
        V->popup_at = 0;                /* the pop-up has gone: draw the page again */
        redraw_all();
    }
    int up = POPUP_LEFT > 0 || BUSFX_ITEM;  /* the BUS FX display too (the user, 2026-12-19) */
                                        /* any pop-up, also one a Roland page left behind (RESAMPLE's */
    if (up != V->popup_up) {            /* "select a pad"): when it goes it blanks the screen (found in */
        V->popup_up = (uint8_t)up;      /* the emulator, 2026-12-18) */
        if (!up)
            redraw_all();
    }
    int efx = Page_HasEfxEdit(cpage_object()) != 0;
    if (efx != V->efx_open) {           /* the effect display came or went: when it goes it leaves */
        V->efx_open = (uint8_t)efx;     /* the screen blank (found in the emulator, 2026-12-18) */
        if (!efx)
            redraw_all();
    }
    int cells = V->looping ? T->cells : 0;      /* the loop may have gone (DEL, undo) or shrunk */
    if (!cells)
        V->sel_on = V->menu = 0;
    else if (V->sel >= cells)
        V->sel = (uint8_t)(cells - 1);
    int32_t now = vamp_loop_now();
    uint32_t sum = 2 * V->paused + 1 + V->want_quant * 8u + V->want_meter + 1024u * V->want_once + 2048u * V->bare;
    sum = sum * 31 + V->want_swing * 2u + V->want_grid * 256u + (V->looping && T->n == 0);
    sum = sum * 31 + V->chords * 2u + 8u * V->want_rec + (Key_IsHeld(KEY_SHIFT) != 0) + 4u * (uint32_t)toast_on();     /* SHIFT: the second knob page */
    sum = sum * 31 + V->sel_on * 512u + V->sel * 16u + V->menu * 4u + V->item;
    sum = sum * 31 + V->track * 64u + V->muted + 8192u * V->chrom_on;
    if (V->chrom_on)
        sum = sum * 31 + (uint32_t)chrom_scale_now() * 16u + (uint32_t)chrom_root_now();
    for (int k = 0; k < TRACKS; k++)
        sum = sum * 2 + (V->tracks[k].n != 0);
    if (cells) {
        int32_t into;
        int bar = vamp_bar_now(V->track, now, &into), pass = vamp_pass(now);
        int32_t len = vamp_bar_len(V->track, bar);
        sum = sum * 31 + (uint32_t)into / (uint32_t)(len / 64 + 1);
        sum = sum * 31 + (uint32_t)pass;
        sum = sum * 31 + (uint32_t)T->length + 7u * (uint32_t)len + 3u * V->want_beats;
        sum = sum * 31 + (uint32_t)T->cells * 4 + V->recording * 2u + T->full;
        for (int i = 0; i < T->cells; i++)
            sum = sum * 31 + T->letters[i];
    } else {
        sum = sum * 31 + V->recording;
        if (V->heard_n) {
            sum = sum * 31 + (uint32_t)now / HIT_STEP;
            sum = sum * 31 + V->heard_count;
        }
    }
    if (sum != DRAWN) {
        DRAWN = sum;
        vamp_bank_lights();             /* tracks, mutes, the selection may have changed */
        cpage_user_activity();          /* the page moves: the screen saver would draw over it */
        cpage_redraw();
    }
}

static char *put_int(char *p, uint32_t v)
{
    char d[12];
    int n = 0;
    do
        d[n++] = (char)('0' + v % 10);
    while (v /= 10);
    while (n)
        *p++ = d[--n];
    return p;
}

/* Chromatic's key, short: CHROM, or the root and the scale (D MAJ, F# PENT MIN) */
static char *put_key(char *p)
{
    static const char roots[12][3] = {"C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"};
    static const char *const scales[7] = {"CHROM", "MAJ", "MIN", "DOR", "PHR", "PENT MAJ", "PENT MIN"};
    int scale = chrom_scale_now(), root = chrom_root_now();
    if (scale <= 0 || scale > 6)
        return put(p, scales[0]);
    p = put(p, roots[((root % 12) + 12) % 12]);
    p = put(p, " ");
    return put(p, scales[scale]);
}

/* After SHIFT + wheel in chromatic: the transpose it plays, once the parameter task has applied the
   step (or 0.2 s on, at the end of the range) */
static void offset_tick(void)
{
    if (!V->offset_at)
        return;
    int root = V->showing == SHOW_ROOT;
    int off = root ? chrom_root_now() : chrom_offset_now();
    if (off == V->offset_before && (uint32_t)(V->clock - V->offset_at) < (uint32_t)TK(0.2f))
        return;
    V->offset_at = 0;
    char text[20], *p;
    if (root) {
        static const char names[12][3] = {"C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"};
        p = put(text, "ROOT ");
        p = put(p, names[((off % 12) + 12) % 12]);
    } else {
        p = put(text, "TRANSPOSE ");
        int t = -off;                   /* semi = table - offset */
        *p++ = t < 0 ? '-' : '+';
        p = put_int(p, (uint32_t)(t < 0 ? -t : t));
    }
    *p = 0;
    toast(text);
}

#define BAR_H 15                        /* the settings on top, with their line */

/* What CTRL 1..3 can set now. RIFF and METER only matter until there is a loop; METER a little
   longer after ONCE, where it can still correct the guess. */
/* An empty track (or no loop yet): CTRL 1 is the hint and the wheel the record mode. With notes:
   CTRL 1 is its swing and the wheel selects a part. CTRL 2 REC (SINGLE / CHORD) and CTRL 3 strength
   always. With SHIFT held, the second page: CTRL 1 the grid. */
static int track_empty(void)
{
    return !V->looping || T->n == 0;
}

static const char *const grid_names[GRIDS] = {"AUTO", "4", "4.3", "8", "8.3", "16", "16.3", "32"};

/* They stand above the screen in the same order: name above value, as sample-knobs shows them. */
static void draw_settings(cpage_ctx *ctx)
{
    int empty = track_empty();
    char quant[8], *p = put_int(quant, V->want_quant);
    p = put(p, "%");
    *p = 0;
    char swing[8];
    p = put_int(swing, V->want_swing);
    p = put(p, "%");
    *p = 0;
    const char *names[3] = {empty ? "METER" : "SWING", "REC", "QUANT"};
    const char *values[3] = {empty ? (V->want_meter == 4 ? "4/4" : V->want_meter == 3 ? "3/4" : "AUTO")
                                   : V->want_swing > 50 ? swing : "OFF",
                             !V->want_rec ? "OFF" : V->chords ? "CHORD" : "SINGLE", quant};
    int n = 3;
    if (Key_IsHeld(KEY_SHIFT)) {        /* the second page */
        names[0] = "GRID";
        values[0] = grid_names[V->want_grid < GRIDS ? V->want_grid : 0];
        n = 1;
    }
    for (int i = 0; i < n; i++) {
        int cx = GFX_W * (2 * i + 1) / 6;
        gfx_font(ctx, FONT_3X5);
        gfx_text_centred(ctx, cx, 0, names[i]);
        gfx_font(ctx, FONT_P);
        gfx_text_centred(ctx, cx, 6, values[i]);
    }
    gfx_fill(ctx, 0, BAR_H - 1, GFX_W - 1, BAR_H - 1);
}

static void draw_loop(cpage_ctx *ctx, int cells)
{
    int32_t now = vamp_loop_now();
    int32_t into;
    int cell = vamp_bar_now(V->track, now, &into);
    int big = cells <= 4, row_n = cells > 8 ? 8 : cells;
    int w = big ? 28 : 16, h = big ? 21 : 13, line = big ? 18 : 9;
    int x0 = (GFX_W - row_n * w) / 2, y0 = big ? 22 : cells > 8 ? 17 : 26;
    gfx_font(ctx, big ? FONT_L1 : FONT_BB1);
    for (int i = 0; i < cells; i++) {   /* the parts; the one that plays is underlined */
        char letter[2] = {(char)('A' + T->letters[i]), 0};
        int cx = x0 + i % 8 * w + w / 2, y = y0 + i / 8 * 18;
        int boxed = V->sel_on && i == V->sel;
        if (boxed) {                    /* the selected part, inverted */
            gfx_fill(ctx, cx - w / 2 + 1, y - 1, cx + w / 2 - 2, y + h);
            gfx_color(ctx, GFX_OFF);
        }
        gfx_text_centred(ctx, cx, y, letter);
        gfx_color(ctx, GFX_ON);
        if (i == cell && V->sel_on)     /* the one that plays: a dot above it while editing */
            gfx_fill(ctx, cx - 1, y - 3, cx, y - 2);
        else if (i == cell)
            gfx_fill(ctx, cx - line / 2, y + h + 1, cx - line / 2 + line - 1, y + h + (cells > 8 ? 1 : 2));
    }
    int32_t all = vamp_bars_before(V->track, cells), done = vamp_bars_before(V->track, cell) + into;
    int x = all > 0 ? (int)((float)done * (float)GFX_W / (float)all) : 0;
    if (x > 0)                          /* how far the loop is */
        gfx_fill(ctx, 0, 54, x < GFX_W ? x - 1 : GFX_W - 1, 55);
}

/* The record modes in the wheel's order, the user's wish: ONCE, TWICE, ONCE + RESTS */
static const uint8_t mode_order[MODES] = {MODE_ONCE, MODE_TWICE, MODE_RESTS};

static int mode_pos(int mode)
{
    for (int i = 0; i < MODES; i++)
        if (mode_order[i] == mode)
            return i;
    return 0;
}

/* A small arrow, 3 wide and 5 high, its tip at x: dir -1 points left, 1 right */
static void arrow(cpage_ctx *ctx, int x, int cy, int dir)
{
    for (int i = 0; i < 3; i++)
        gfx_fill(ctx, x - dir * i, cy - i, x - dir * i, cy + i);
}

/* Before there is a loop: what to do, and a tick for every hit that was heard */
static void draw_listening(cpage_ctx *ctx)
{
    char buf[16], *p = buf;
    int32_t now = V->clock;
    int n = V->heard_n, beats = V->plan.beats;
    int32_t length = V->plan.length;
    if (V->want_once == MODE_ONCE && n && beats > 0 && V->plan_for == V->plan_asked) {
        int32_t beat = length / beats, left = vamp_starts_in(now);
        p = put(p, "IN ");
        p = put_int(p, left > 0 ? (uint32_t)(left / (beat + 1) + 1) : 0);
        *p = 0;
    } else {
        p = put(p, !V->recording ? "REC OFF" : V->want_once == MODE_RESTS ? "ONCE + RESTS"
                   : V->want_once ? "PLAY IT ONCE" : "PLAY IT TWICE");
        *p = 0;
    }
    gfx_font(ctx, FONT_BB1);
    gfx_text_centred(ctx, GFX_W / 2, 25, buf);
    if (V->chrom_on) {
        char key[16], *q = put_key(key);
        *q = 0;
        gfx_font(ctx, FONT_3X5);
        gfx_text_right(ctx, GFX_W - 1, 58, key);
        gfx_font(ctx, FONT_BB1);
    }
    if (V->recording && buf[0] != 'I') {        /* the record mode: where the wheel can go */
        int pos = mode_pos(V->want_once);
        if (pos > 0)
            arrow(ctx, 1, 30, -1);
        if (pos < MODES - 1)
            arrow(ctx, GFX_W - 2, 30, 1);
    }
    for (int i = 0; i < n && i < MAX_HIST; i++) {
        int32_t ago = (now - V->heard[i].t) / HIT_STEP;
        if (ago >= 0 && ago < GFX_W)
            gfx_fill(ctx, GFX_W - 1 - ago, V->heard[i].pad == PAD_REST ? 54 : 49, GFX_W - 1 - ago, 55);
    }
}

/* ---- sequence edit: the VALUE wheel selects a part, a press opens its menu ---- */

enum { MENU_NONE, MENU_OPEN, MENU_MOVING, MENU_LENGTH, MENU_PHASE };
enum { ITEM_MOVE, ITEM_DELETE, ITEM_DUPLICATE, ITEM_REVERSE, ITEM_LENGTH, ITEM_PHASE, MENU_N };
static const char *const menu_items[MENU_N] = {"MOVE", "DELETE", "DUPLICATE", "REVERSE", "LENGTH", "PHASE"};
#define MENU_ROW 8

static void draw_menu(cpage_ctx *ctx)
{
    int x0 = 30, x1 = GFX_W - 31, y0 = 6;     /* covers the knob row while it is open */
    gfx_color(ctx, GFX_OFF);
    gfx_fill(ctx, x0, y0, x1, y0 + 4 + MENU_ROW * MENU_N);
    gfx_color(ctx, GFX_ON);
    gfx_frame(ctx, x0, y0, x1, y0 + 4 + MENU_ROW * MENU_N);
    gfx_font(ctx, FONT_P);
    for (int i = 0; i < MENU_N; i++) {
        int y = y0 + 3 + MENU_ROW * i;
        if (i == V->item) {
            gfx_fill(ctx, x0 + 2, y - 1, x1 - 2, y + MENU_ROW - 2);
            gfx_color(ctx, GFX_OFF);
        }
        gfx_text_centred(ctx, GFX_W / 2, y, menu_items[i]);
        gfx_color(ctx, GFX_ON);
    }
}

static int playing_part(int cells)
{
    (void)cells;
    return vamp_bar_now(V->track, vamp_loop_now(), 0);
}

/* Hand an edit to SMPL_TASK; 0 while the one before isn't done yet */
static int post_edit(int op, int dir)
{
    if (V->edit_asked != V->edit_done)
        return 0;
    V->edit_op = (uint8_t)op;
    V->edit_cell = V->sel;
    V->edit_dir = (int8_t)dir;
    __asm__ volatile("" ::: "memory");
    V->edit_asked++;
    return 1;
}

static int notes_in(int cell)
{
    int k = 0, n = T->n;
    for (int i = 0; i < n; i++)
        k += T->notes[i].cell == cell;
    return k;
}

static void edit_wheel(int dir)
{
    int cells = T->cells;
    if (!V->sel_on) {
        V->sel_on = 1;
        V->menu = MENU_NONE;
        V->sel = (uint8_t)(cells ? playing_part(cells) : 0);
    } else if (V->menu == MENU_OPEN) {
        int i = V->item + dir;
        V->item = (uint8_t)(i < 0 ? 0 : i >= MENU_N ? MENU_N - 1 : i);
    } else if (V->menu == MENU_LENGTH) {
        int n = V->want_beats + dir;
        V->want_beats = (uint8_t)(n < 1 ? 1 : n > MAX_BEATS ? MAX_BEATS : n);
    } else if (V->menu == MENU_PHASE) {
        post_edit(EDIT_PHASE, dir);
    } else if (V->menu == MENU_MOVING) {
        int to = V->sel + dir;
        if (to >= 0 && to < cells && post_edit(EDIT_MOVE, dir))
            V->sel = (uint8_t)to;
    } else {
        int i = V->sel + dir;
        V->sel = (uint8_t)(i < 0 ? 0 : i >= cells ? cells - 1 : i);
    }
    cpage_redraw();
}

static void edit_press(void)
{
    int cells = T->cells;
    if (!V->sel_on) {
        edit_wheel(0);
        return;
    }
    if (V->menu == MENU_NONE) {
        V->menu = MENU_OPEN;
        V->item = 0;
    } else if (V->menu == MENU_MOVING || V->menu == MENU_PHASE) {
        V->menu = MENU_NONE;
    } else if (V->menu == MENU_LENGTH) {        /* the number chosen: the selected bar's beats */
        V->menu = MENU_NONE;
        if (V->want_beats != vamp_bar_beats(V->track, V->sel))
            post_edit(EDIT_LENGTH, V->want_beats);
    } else if (V->item == ITEM_MOVE) {
        V->menu = MENU_MOVING;
    } else if (V->item == ITEM_PHASE) {
        V->menu = MENU_PHASE;
    } else if (V->item == ITEM_LENGTH) {
        V->menu = MENU_LENGTH;
        V->want_beats = (uint8_t)vamp_bar_beats(V->track, V->sel);
    } else {
        V->menu = MENU_NONE;
        if (V->item == ITEM_DELETE && cells == 1)
            popup("THE ONLY PART: DEL", POPUP_MS);
        else if (V->item == ITEM_DUPLICATE && (cells >= MAX_CELLS || T->n + notes_in(V->sel) > MAX_NOTES))
            popup("LOOP IS FULL", POPUP_MS);
        else if (post_edit(V->item == ITEM_DELETE ? EDIT_DELETE : V->item == ITEM_DUPLICATE ? EDIT_DUPLICATE
                           : EDIT_REVERSE, 0)) {
            if (V->item == ITEM_DELETE && V->sel == cells - 1)
                V->sel = (uint8_t)(cells - 2);
            else if (V->item == ITEM_DUPLICATE)
                V->sel = (uint8_t)(V->sel + 1);     /* on the copy */
        }
    }
    cpage_redraw();
}

/* EXIT steps back: the menu, moving, the selection; 0 when there was nothing to close */
static int edit_exit(void)
{
    if (!V->sel_on)
        return 0;
    if (V->menu != MENU_NONE)
        V->menu = MENU_NONE;
    else
        V->sel_on = 0;
    cpage_redraw();
    return 1;
}

/* ---- tracks: SHIFT + BANK A..E selects one; on the selected one it mutes or unmutes it ---- */

static const char *track_key(int k)
{
    if (k != V->track || V->want_track != V->track) {
        V->want_track = (uint8_t)k;
        V->sel_on = V->menu = 0;
        return k == 0 ? "VAMP: TRACK A" : k == 1 ? "VAMP: TRACK B" : k == 2 ? "VAMP: TRACK C"
             : k == 3 ? "VAMP: TRACK D" : "VAMP: TRACK E";
    }
    V->muted ^= (uint8_t)(1u << k);
    return V->muted >> k & 1 ? "VAMP: TRACK MUTED" : "VAMP: TRACK ON";
}

/* Bottom middle: the five tracks, small. The selected one inverted, empty ones a dot, muted ones struck. */
static void draw_tracks(cpage_ctx *ctx)
{
    gfx_font(ctx, FONT_3X5);
    for (int k = 0; k < TRACKS; k++) {
        int x = 45 + 8 * k, sel = k == V->track, used = V->tracks[k].n != 0;
        if (sel) {
            gfx_fill(ctx, x - 1, 57, x + 4, 63);
            gfx_color(ctx, GFX_OFF);
        }
        if (used || sel) {
            char name[2] = {(char)('A' + k), 0};
            gfx_text(ctx, x, 58, name);
            if (V->muted >> k & 1)
                gfx_line(ctx, x - 1, 60, x + 4, 60);
        } else {
            gfx_fill(ctx, x + 1, 61, x + 2, 62);
        }
        gfx_color(ctx, GFX_ON);
    }
}

/* ---- the chromatic page while Vamp runs ----
   Its title line ("CHROMATIC MODE", font 15 at y 2, above the pad cells at y 18) becomes the selected
   track and its part playing / parts: "VAMP A  2/4", to see whether a line fits or wants COPY.
   chrom.c calls this after Roland's draw and update (always: they drew his title) and after his
   tick (only when the text changed). */
#define PAGE_CTX_OF(page) (((cpage_ctx **)(page))[0x34 / 4])

static uint32_t chrom_title(void)
{
    if (!V->looping)
        return 0;
    int k = V->track, cells = V->tracks[k].cells;   /* read once: SMPL_TASK may change them */
    if (cells < 1 || cells > MAX_CELLS)
        return 0;
    if (cells == 1 && V->tracks[k].n == 0)
        return 1u << 30 | (uint32_t)k << 16;        /* listening: just the track */
    int cell = vamp_bar_now(k, vamp_loop_now(), 0);
    return 1u << 31 | (uint32_t)k << 16 | (uint32_t)cell << 8 | (uint32_t)cells;
}

#define CHROM_TAG_X 90                  /* right of the pad cells (x 8..84) */
#define CHROM_TAG_Y 49

int vamp_chrom_title_text(uint32_t title, char *buf)    /* also for the PC preview */
{
    char *p = put(buf, "VAMP");
    if (title >> 30 == 1) {
        *p++ = ' ';
        *p++ = (char)('A' + (title >> 16 & 0xFF));
    } else if (title >> 31) {
        *p++ = ' ';
        *p++ = (char)('A' + (title >> 16 & 0xFF));
        *p++ = ' ';
        *p++ = ' ';
        p = put_int(p, (title >> 8 & 0xFF) + 1);
        *p++ = '/';
        p = put_int(p, title & 0xFF);
    }
    *p = 0;
    return (int)(p - buf);
}

void vamp_chrom_title(void *page, int from_tick)
{
    if (!vamp_on || !vamp_ready || V->cmd_start || V->cmd_stop || CURRENT_PAGE != PAGE_CHROMATIC)
        return;
    cpage_ctx *ctx = PAGE_CTX_OF(page);
    if (!ctx || Page_HasEfxEdit(page))  /* the effect display has the screen */
        return;
    uint32_t title = chrom_title();     /* every tick: the page's items may have painted over it */
    CHROM_TITLE = title;
    char buf[24];
    vamp_chrom_title_text(title, buf);
    char *parts = buf;                          /* "VAMP A  2/4": the track above, the part below */
    while (*parts && *parts != '/')
        parts++;
    while (parts > buf && parts[-1] != ' ')
        parts--;
    if (parts > buf && *parts) {
        char *end = parts;
        while (end > buf && end[-1] == ' ')
            end--;
        *end = 0;
    } else {
        parts = 0;
    }
    if (from_tick)
        Ctx_Begin(ctx);
    /* Bottom right, which Roland leaves empty: its title row shows the scale and must stay. */
    gfx_color(ctx, GFX_OFF);
    gfx_fill(ctx, CHROM_TAG_X, CHROM_TAG_Y, GFX_W - 1, GFX_H - 1);
    gfx_color(ctx, GFX_ON);
    gfx_font(ctx, FONT_3X5);
    gfx_text_right(ctx, GFX_W - 1, CHROM_TAG_Y + 1, buf);
    if (parts)
        gfx_text_right(ctx, GFX_W - 1, CHROM_TAG_Y + 8, parts);
    if (from_tick)
        Ctx_End(ctx);
}

static void vamp_draw(cpage_ctx *ctx)
{
    int t = splash_ms();
    if (t < T_LEAVE) {
        splash_draw(ctx, t);
        return;
    }
    if (vamp_ready && !V->cmd_start) {
        draw_settings(ctx);
        /* read once: SMPL_TASK may clear the loop while we draw */
        int cells = V->looping ? T->cells : 0;
        if (cells) {
            uint32_t beat = (uint32_t)(V->beat > 0 ? V->beat : 1);
            char buf[16], *p = put_int(buf, ((uint32_t)(60 * TK_PER_S) + beat / 2) / beat);
            p = put(p, " BPM");
            *p = 0;
            if (T->n || cells > 1)
                draw_loop(ctx, cells);
            else                        /* an empty track listens for a riff of its own */
                draw_listening(ctx);
            gfx_font(ctx, FONT_3X5);
            gfx_text(ctx, 0, 58, buf);
            if (V->sel_on && V->menu == MENU_MOVING)
                gfx_text_right(ctx, GFX_W - 1, 58, "< MOVE >");
            else if (V->sel_on && V->menu == MENU_PHASE)
                gfx_text_right(ctx, GFX_W - 1, 58, "< PHASE >");
            else if (V->sel_on && V->menu == MENU_LENGTH) {
                char len[16], *q = put(len, "<");     /* tight: "<16 BEATS>" clears the tracks */
                q = put_int(q, V->want_beats);
                q = put(q, V->want_beats == 1 ? " BEAT>" : " BEATS>");
                *q = 0;
                gfx_text_right(ctx, GFX_W - 1, 58, len);
            }
            else {                      /* the user's: REC while recording, else nothing; C: chromatic */
                char st[28], *q = put(st, V->paused ? "PAUSED" : "");     /* REC: on the knob (CTRL 2) */
                if (V->chrom_on) {      /* the key the pads play (the user, 2026-12-19) */
                    if (q > st)
                        q = put(q, "  ");
                    q = put_key(q);
                }
                *q = 0;
                gfx_text_right(ctx, GFX_W - 1, 58, st);
            }
            draw_tracks(ctx);
            if (V->sel_on && V->menu == MENU_OPEN)
                draw_menu(ctx);
        } else {
            draw_listening(ctx);
        }
    }
    draw_toast(ctx);
    if (t < T_END)
        splash_draw(ctx, t);
}

/* DEL + pad on our page, to SMPL_TASK (vamp_delete_key); one at a time */
static void delete_pad(int pad)
{
    int hit = 0;
    if (V->looping)
        for (int i = 0; i < T->n; i++)
            hit |= T->notes[i].pad == pad && T->notes[i].note == PLAIN;
    if (!hit) {
        popup("NOTHING TO DELETE", POPUP_MS);
        return;
    }
    if (V->del_done != V->del_asked)
        return;
    V->del_pad = (uint8_t)pad;
    V->del_note = PLAIN;
    V->del_asked++;
    popup("PAD DELETED", POPUP_MS);
}

static int vamp_pad(void *page, int down, int pad, int velocity)
{
    if (down && pad == PAD_CHROMATIC && Key_IsHeld(KEY_SHIFT)) {
        /* Chromatic on Vamp's own page (backlog round 6, the user): Roland's Chromatic Mode, which
           Page_HandlePad below follows; Vamp's page stays. Roland's chromatic page isn't opened. */
        splash_end();
        int on = !Param_Get(PARAM_STORE, P_CHROMATIC, -1);
        Param_Set(PARAM_STORE, P_CHROMATIC, on, -1);
        V->chrom_on = (uint8_t)on;
        show(on ? "VAMP: CHROMATIC" : "VAMP: PADS", 1);
        return 1;
    }
    if (Key_IsHeld(KEY_DEL)) {          /* DEL + pad: its notes leave the track; it doesn't sound */
        V->del_alone = 0;
        if (down && vamp_ready && pad >= 0 && pad < 16)
            delete_pad(PadStore_Get(PAD_STORE, 0, 0) * 16 + pad);
        return 1;
    }
    if (V->chrom_on && down)
        chrom_refresh();                /* the pad tables, as Roland's chromatic page before a pad */
    Page_HandlePad(page, down, pad, velocity);
    REDRAW_FLAGS = 0xFFFF;              /* as the top screen does after it */
    if (down && SPLASH)
        splash_end();
    return 1;
}

#define KNOB_REST_MS 500                /* a knob at rest this long must move 2 steps: pot jitter */

static void vamp_knob(int knob, int v)
{
    if (Page_HasEfxEdit(cpage_object())) {
        Knob_ToEffect(cpage_object(), knob, v);
        return;
    }
    if (!vamp_ready || knob < 1 || knob > 3)
        return;
    int k = knob - 1, moved = v - KNOB_POS[k];
    uint32_t now = SYS_MS;
    if (now - KNOB_MS[k] > KNOB_REST_MS && moved < 2 && moved > -2)
        return;
    KNOB_POS[k] = (uint8_t)v;
    KNOB_MS[k] = now;
    if (Key_IsHeld(KEY_SHIFT)) {        /* the second page: GRID only */
        if (knob != 1)
            return;
        V->want_grid = (uint8_t)(v * GRIDS >> 7);
    } else if (knob == 1 && track_empty())
        V->want_meter = v < 43 ? 0 : v < 86 ? 4 : 3;
    else if (knob == 1)
        V->want_swing = (uint8_t)(50 + (v * 26 >> 7));         /* 50 (off) .. 75 % */
    else if (knob == 2) {               /* REC: SINGLE / CHORD / OFF (the user, 2026-12-19: REC's on/off */
        V->chords = v >= 43 && v < 86;  /* went here, freeing the REC button and the screen's corner) */
        V->want_rec = v < 86;
    }
    else
        V->want_quant = (uint8_t)((v * 21 >> 7) * 5);   /* 0..100 % in steps of 5 */
    if (SPLASH)
        splash_end();
    cpage_redraw();
}

/* Effect buttons. Roland's code takes them only on a fixed list of pages, so it sees the chromatic
   page here, where they work the same way. One difference, the user's wish: the button of an effect that
   is on, but not on the screen, only brings it there; Roland would turn it off. */
static int effect_key(int down, int key)
{
    void *page = cpage_object();
    int bus = PickStore_Get(PICK_STORE, 0x3A, 0);
    if (key < KEY_EFFECT_1 || key > KEY_EFFECT_6 || !page)
        return 0;
    if (!Key_IsHeld(KEY_SHIFT) && !Key_IsHeld(KEY_VALUE_PRESS) && !Key_IsHeld(KEY_REMAIN)
            && Efx_Get(EFX, EFX_LIT, bus) == key - KEY_EFFECT_1 + 1) {
        if (down && !Page_HasEfxEdit(page)) {
            EfxEdit_OpenOn(page, 1);
            EFFECT_OPENED = (uint32_t)key;
            REDRAW_FLAGS = 0xFFFF;
            return 1;
        }
        /* MFX turns off on release, if VALUE hasn't picked another effect meanwhile */
        if (!down && EFFECT_OPENED == (uint32_t)key && key == KEY_EFFECT_6
                && Efx_Get(EFX, EFX_MFX, bus) == MFX_SHOWN[bus]) {
            EFFECT_OPENED = 0;
            return 1;
        }
    }
    EFFECT_OPENED = 0;
    uint16_t was = CURRENT_PAGE;
    CURRENT_PAGE = PAGE_CHROMATIC;
    TopScreen_HandleKey(page, down, key);
    CURRENT_PAGE = was;
    return 1;
}

/* The sample mode row (BPM SYNC, GATE, LOOP, REVERSE, ROLL) works on the selected pad as on the top
   screen, which passes their presses, and the releases of REVERSE and ROLL, to TopScreen_HandleKey.
   (Its filters before that act only in a MIDI controller mode.) SHIFT + REVERSE, a pad mute mode, is
   for the top screen only: Roland checks the page. */
static int sample_row_key(int down, int key)
{
    if (key < KEY_BPM_SYNC || key > KEY_ROLL || (!down && key < KEY_REVERSE))
        return key >= KEY_BPM_SYNC && key <= KEY_ROLL;
    TopScreen_HandleKey(cpage_object(), down, key);
    REDRAW_FLAGS = 0xFFFF;              /* their lights */
    return 1;
}

/* Keys that are Roland's as on the top screen, down and up: BUS FX (which bus the effect buttons
   show; SHIFT + BUS FX its page) and REMAIN (+ pad). Its handler takes them, release included. */
/* Roland's features that are off in Vamp (the user, 2026-12-18): sampling (REC, SHIFT + REC: REC is
   Vamp's), copy (COPY is Vamp's x2, SHIFT + COPY), pattern select. 1 = swallow. */
static int blocked(int key)
{
    return key == KEY_PATTERN_SELECT || key == KEY_REC || key == KEY_COPY;
}

/* hooks.S hook_ui_message: every UI message before any page (UI task). While Vamp runs, Roland's
   pages other than Vamp's and the chromatic page (both take these keys themselves) don't get
   PATTERN SELECT and COPY: pattern select and copy are off in Vamp (the user, 2026-12-18; the
   explorer reached them from SHIFT + PITCH/SPEED and RESAMPLE). REC and DEL stay: on RESAMPLE's page
   REC starts the resampling. 1 = swallowed. */
int vamp_ui_message(const int16_t *msg)
{
    int type = msg[0], key = msg[1];
    if ((type != 5 && type != 6) || key < 0 || key >= 96)
        return 0;
    uint32_t bit = 1u << (key & 31), *w = &V->swallowed[key >> 5];
    if (type == 6) {                    /* the release of a swallowed press */
        if (!vamp_ready || !(*w & bit))
            return 0;
        *w &= ~bit;
        return 1;
    }
    if (!vamp_on || !vamp_ready || V->cmd_start || V->cmd_stop)
        return 0;
    if (key != KEY_PATTERN_SELECT && key != KEY_COPY)
        return 0;
    int page = UI_GetCurrentPage();
    if (page == CPAGE_HOST_ID || page == PAGE_CHROMATIC || page == PAGE_TOP)
        return 0;
    *w |= bit;
    return 1;
}

/* hooks.S hook_request_page, from UI_RequestPage(id), the UI task. A Roland page opened from Vamp
   (START/END, RESAMPLE, ...) that leaves by asking for the top screen comes back to Vamp instead,
   as the pages that go "back" do (found in the emulator, 2026-12-18). Vamp's own EXIT goes back. */
int vamp_page_request(int id)
{
    if (id == PAGE_TOP && vamp_on && vamp_ready && !V->cmd_start && !V->cmd_stop
            && cpage_requested() == &vamp_page && !cpage_current()
            && UI_GetCurrentPage() != PAGE_TOP && UI_GetCurrentPage() != CPAGE_HOST_ID)
        return CPAGE_HOST_ID;
    return id;
}

/* Pass-through (backlog round 5, item 6): a key Vamp doesn't own goes to the top screen's own key
   handlers, with Vamp's page as the page, as if the top screen showed. Its release goes there only
   if its press did (Roland's handler toggles BUS FX on any call: on the way up too it toggled back). */
static int pass_down(int key)
{
    if (key < 0 || key >= 96)
        return 1;
    V->passed[key >> 5] |= 1u << (key & 31);
    TopScreen_KeyDown(cpage_object(), key);
    REDRAW_FLAGS = 0xFFFF;
    cpage_redraw();
    return 1;
}

static int pass_up(int key)
{
    if (key < 0 || key >= 96 || !(V->passed[key >> 5] >> (key & 31) & 1))
        return 0;
    V->passed[key >> 5] &= ~(1u << (key & 31));
    TopScreen_KeyUp(cpage_object(), key);
    REDRAW_FLAGS = 0xFFFF;
    return 1;
}

/* DEL, and BANK while DEL is held, were all ours on the way down: Roland doesn't see them come up */
static int vamp_key_up(int key)
{
    if (key == KEY_DEL || (Key_IsHeld(KEY_DEL) && key >= KEY_BANK_A && key <= KEY_BANK_E))
        return 1;
    return effect_key(0, key) || sample_row_key(0, key) || pass_up(key);
}

/* The VALUE wheel: on an empty track the record mode, else it selects a part (sequence edit) */
static void wheel(int dir)
{
    if (!track_empty()) {
        edit_wheel(dir);
        return;
    }
    int m = mode_pos(V->want_once) + (dir > 0 ? 1 : dir < 0 ? -1 : 0);   /* ONCE, TWICE, RESTS */
    V->want_once = mode_order[m < 0 ? 0 : m >= MODES ? MODES - 1 : m];
    cpage_redraw();
}

/* Chromatic on Vamp's page, the wheel (as keys or as encoder turns): SHIFT + wheel moves the grid a
   semitone (the user), REMAIN + wheel the voices as on Roland's chromatic page. 1 = taken. */
static int chrom_wheel(int key)
{
    if (!V->chrom_on || !vamp_ready || V->cmd_start || Page_HasEfxEdit(cpage_object()))
        return 0;
    if (Key_IsHeld(KEY_REMAIN))
        return chrom_voices_key(cpage_object(), key);
    if (Key_IsHeld(KEY_ROLL)) {         /* ROLL + wheel: the root, as on Roland's chromatic page */
        if (!V->offset_at || V->showing != SHOW_ROOT)
            V->offset_before = (int16_t)chrom_root_now();
        if (chrom_root_step(key == KEY_WHEEL_UP ? 1 : -1) < 0) {
            show("VAMP: NO SCALE (ENTER)", 1);
            return 1;
        }
        V->showing = SHOW_ROOT;
        V->offset_at = V->clock | 1;
        return 1;
    }
    if (!Key_IsHeld(KEY_SHIFT))
        return 0;
    if (!V->offset_at || V->showing != SHOW_TRANSPOSE)
        V->offset_before = (int16_t)chrom_offset_now();
    chrom_offset_step(key == KEY_WHEEL_UP ? -1 : 1);       /* up = higher: semi = table - offset */
    V->showing = SHOW_TRANSPOSE;
    V->offset_at = V->clock | 1;        /* offset_tick shows where it is */
    return 1;
}

static int vamp_key_down(int key)
{
    if (SPLASH)
        splash_end();
    if (effect_key(1, key))
        return 1;
    if (key == KEY_EXIT) {
        if (Page_HasEfxEdit(cpage_object())) {          /* back to Vamp, the effect stays on */
            TopScreen_HandleKey(cpage_object(), 1, key);
            return 1;
        }
        if (edit_exit())
            return 1;
        if (V->chrom_on) {              /* the user: EXIT leaves chromatic first, then Vamp */
            chrom_end();
            show("VAMP: PADS", 1);
            redraw_all();
            return 1;
        }
        V->cmd_stop = 1;
        chrom_end();                    /* Vamp ends, and the chromatic it turned on */
        return 0;                       /* page.c: back */
    }
    if (sample_row_key(1, key))
        return 1;
    if (V->chrom_on && !Page_HasEfxEdit(cpage_object())     /* chromatic: the voices, as on */
            && key == KEY_REMAIN
            && chrom_voices_key(cpage_object(), key))        /* Roland's chromatic page */
        return 1;
    if ((key == KEY_WHEEL_DOWN || key == KEY_WHEEL_UP) && chrom_wheel(key))
        return 1;
    if (key == KEY_VALUE_PRESS && V->chrom_on && !Page_HasEfxEdit(cpage_object())
            && !Key_IsHeld(KEY_SHIFT)) {        /* the user: ENTER changes the scale in chromatic */
        static const char *const scales[7] = {"SCALE: CHROMATIC", "SCALE: MAJOR", "SCALE: MINOR",
            "SCALE: DORIAN", "SCALE: PHRYGIAN", "SCALE: PENTA MAJOR", "SCALE: PENTA MINOR"};
        show(scales[chrom_scale_next()], 1);
        return 1;
    }
    if (vamp_ready && !V->cmd_start && !Key_IsHeld(KEY_SHIFT) && !Page_HasEfxEdit(cpage_object())) {
        if (key == KEY_WHEEL_DOWN || key == KEY_WHEEL_UP) {
            V->wheel_keys = 1;
            wheel(key == KEY_WHEEL_UP ? 1 : -1);
            return 1;
        }
        if (key == KEY_VALUE_PRESS && !track_empty()) {
            edit_press();
            return 1;
        }
    }
    if (key == KEY_WHEEL_DOWN || key == KEY_WHEEL_UP || key == KEY_VALUE_PRESS)
        return 1;                       /* Vamp's, also where it doesn't use them now */
    char buf[24];
    if (Key_IsHeld(KEY_SHIFT) && !Key_IsHeld(KEY_DEL)) {
        if (key >= KEY_BANK_A && key <= KEY_BANK_E) {
            show(track_key(key - KEY_BANK_A), 1);
            return 1;
        }
        const char *text = command(key, buf);
        if (!text)                      /* SHIFT + a key Vamp doesn't use: Roland's, unless it's off */
            return blocked(key) ? 1 : pass_down(key);
        show(text, 1);
        return 1;
    }
    int held_del = Key_IsHeld(KEY_DEL);
    const char *text = command(key, buf);
    if (held_del || key == KEY_DEL) {   /* the page shows the rest itself */
        show(text, 1);
        return 1;
    }
    if (key == KEY_COPY && V->looping && (2 * T->cells > MAX_CELLS || 2 * T->n > MAX_NOTES))
        popup("LOOP IS FULL", POPUP_MS);
    if (key == KEY_REC_SETTING && vamp_ready) {     /* SINGLE -> CHORD -> OFF -> SINGLE */
        if (!V->want_rec) {
            V->want_rec = 1;
            V->chords = 0;
        } else if (!V->chords)
            V->chords = 1;
        else
            V->want_rec = 0;
        popup(!V->want_rec ? "REC: OFF" : V->chords ? "REC: CHORD" : "REC: SINGLE", POPUP_MS);
    }
    if (key >= KEY_BANK_A && key <= KEY_BANK_E) {
        TopScreen_HandleKey(cpage_object(), 1, key);
        cpage_redraw();
    }
    if (!text && key != KEY_REC_SETTING && !(key >= KEY_BANK_A && key <= KEY_BANK_E) && !blocked(key))
        return pass_down(key);          /* not Vamp's: as on the top screen */
    return 1;
}

/* The wheel as an encoder message, in case it doesn't come as keys on our page (not known yet) */
static int vamp_encoder(int index, int delta)
{
    if (index == 0 && delta && chrom_wheel(delta > 0 ? KEY_WHEEL_UP : KEY_WHEEL_DOWN))
        return 1;                       /* chromatic: SHIFT / REMAIN + wheel (the emulator's wheel) */
    if (index != 0 || V->wheel_keys || !vamp_ready || V->cmd_start || Key_IsHeld(KEY_SHIFT)
            || Page_HasEfxEdit(cpage_object()))
        return 0;
    wheel(delta > 0 ? 1 : -1);
    return 1;
}

const struct cpage vamp_page = {
    .encoder = vamp_encoder,
    .draw = vamp_draw,
    .tick = vamp_tick,
    .key_down = vamp_key_down,
    .key_up = vamp_key_up,
    .pad = vamp_pad,
    .knob = vamp_knob,
    .tick_ms = 30,
};
