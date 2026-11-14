/* Sample info on the main screen (patch "sample-info", docs/app1/topics/sample-info.md).
 *
 * The main screen's item (FUN_8014A740) shows the selected pad's BPM in the 35 x 48
 * seven-segment font (id 28), digits spaced out, right-aligned with one Ctx_DrawTextRight
 * call at 0x8014AA98 that all three layouts of the item reach. The patch turns that call
 * into a jump to hook_top_bpm (hooks.S), which calls sampleinfo_draw with the same arguments
 * plus the item, then continues after the call. The area is already cleared, ink and font
 * are set (white on black, font 28), and Roland draws the pattern box, lock icon and the rest
 * on top afterwards, as he does over his BPM.
 *
 * Instead of the BPM we draw, from the top of the BPM's area:
 *   the pad's sample name (the largest font it fits in),
 *   Roland's BPM text in a 12 x 13 font with a small "BPM" after it,
 *   SPEED (or SYNC), PITCH (semitones + cents as one number) and VOLUME in three columns,
 *   in the order of the CTRL 1-3 knobs.
 * While key 0x12 is held Roland shows a tempo there instead of the pad's BPM; that stays big.
 */
#include <stdint.h>

#include "imports.h"

typedef struct DrawCtx DrawCtx;                 /* Roland's drawing context, surface at +0 */

#define PARAM_STORE ((void *)IMP(g_param_store))
#define Param_Get ((int (*)(void *, int, int))IMP(Param_Get))
#define Key_IsHeld ((int (*)(int))IMP(Key_IsHeld))
#define Ctx_SetFont ((void (*)(DrawCtx *, int))IMP(Ctx_SetFont))
#define Ctx_DrawText ((int (*)(DrawCtx *, int, int, const char *))IMP(DrawText))
#define Ctx_DrawTextRight ((void (*)(DrawCtx *, int, int, const char *))IMP(Ctx_DrawTextRight))
#define Ctx_DrawTextCentred ((void (*)(DrawCtx *, int, int, const char *))IMP(DrawTextCentred))
#define PadName_Get ((const char *(*)(int))IMP(PadName_Get))   /* (bank * 16 + pad): name or "EMPTY" */

#define ITEM_PAD(item) (*(const int16_t *)((const uint8_t *)(item) + 0xA4))  /* the pad it shows */

#define KEY_TEMPO 0x12          /* held: Roland shows a tempo instead of the pad's BPM */

#define P_TEMPO_SYNC 0x6E
#define P_PITCH 0x73            /* semitones */
#define P_FINE 0x74             /* cents */
#define P_SPEED 0x76            /* percent x 100 */
#define P_VOLUME 0x69           /* 0..127 */
#define P_VINYL 0x77            /* 1: pitch and tempo together, through SPEED */

#define FONT_BIG 28             /* Roland's BPM font */
#define FONT_P 14               /* 6 x 7 */
#define FONT_S2 19              /* 12 x 13 */
#define FONT_TINY 29            /* 3x5_P, the status line's font */

#define LEFT 22                 /* right of the pattern box, lock icon and side panel */
#define LIMIT 58                /* above the bottom item (y 60..63) */

/* Name fonts, largest first: id, height */
static const uint8_t name_fonts[][2] = {{3, 14}, {2, 12}, {4, 10}, {FONT_P, 7}, {FONT_TINY, 6}};

static int slen(const char *s)
{
    int n = 0;
    while (s[n])
        n++;
    return n;
}

/* Width in pixels of the first n characters of s in font, measured as DrawTextCentred does
   (surface slot 0x13C: rect {0, 0, width - 2, height - 2}). */
static int text_width_n(DrawCtx *ctx, int font, const char *s, int n)
{
    void *surf = *(void **)ctx;
    void **vt = *(void ***)surf;
    int32_t r[4] = {0, 0, -2, -2};
    ((void (*)(void *, int32_t *, int, const char *, int))vt[0x13C / 4])(surf, r, font, s, n);
    return r[2] + 2;
}

static int text_width(DrawCtx *ctx, int font, const char *s)
{
    return text_width_n(ctx, font, s, slen(s));
}

static char *put_str(char *p, const char *s)
{
    while (*s)
        *p++ = *s++;
    *p = 0;
    return p;
}

static char *put_uint(char *p, unsigned v)
{
    char tmp[10];
    int n = 0;
    do {
        tmp[n++] = '0' + v % 10;
        v /= 10;
    } while (v);
    while (n)
        *p++ = tmp[--n];
    *p = 0;
    return p;
}

/* v / 100 with 'decimals' digits after the point (1 or 2), rounded half up in magnitude */
static char *put_hundredths(char *p, int v, int decimals, int plus)
{
    if (v < 0) {
        *p++ = '-';
        v = -v;
    } else if (plus && v > 0) {
        *p++ = '+';
    }
    unsigned u = (unsigned)v;
    if (decimals == 1)
        u = (u + 5) / 10;
    unsigned scale = decimals == 1 ? 10 : 100;
    p = put_uint(p, u / scale);
    unsigned frac = u % scale;
    if (frac) {
        *p++ = '.';
        if (decimals == 2 && frac < 10)
            *p++ = '0';
        if (decimals == 2 && frac % 10 == 0)
            frac /= 10;
        p = put_uint(p, frac);
    }
    return p;
}

/* 1200 * log2(speed / 10000), rounded: the pitch of a VINYL pad, whose SPEED (x 100)
   moves pitch and tempo together (no libm: exponent bits plus an atanh series for the
   mantissa, error well below a cent). */
static int speed_cents(int speed)
{
    if (speed <= 0)
        return 0;
    union { float f; uint32_t u; } x = {.f = (float)speed / 10000.0f};
    int e = (int)((x.u >> 23) & 0xFF) - 127;
    x.u = (x.u & 0x007FFFFFu) | 0x3F800000u;        /* mantissa in [1, 2) */
    float y = (x.f - 1.0f) / (x.f + 1.0f), y2 = y * y;
    float ln = 2.0f * y * (1.0f + y2 * (1.0f / 3 + y2 * (1.0f / 5 + y2 * (1.0f / 7 + y2 / 9))));
    float c = 1200.0f * ((float)e + ln * 1.44269504f);
    return (int)(c < 0 ? c - 0.5f : c + 0.5f);
}

/* The pad's name: up to 23 characters, trailing spaces dropped */
static void pad_name(int pad, char *out)
{
    const char *s = PadName_Get(pad);
    int n = 0;
    if (s)
        while (n < 23 && s[n])
            n++;
    for (int i = 0; i < n; i++)
        out[i] = s[i];
    while (n > 0 && out[n - 1] == ' ')
        n--;
    out[n] = 0;
}

/* Called instead of Roland's Ctx_DrawTextRight(ctx, x, y, bpm) (hooks.S hook_top_bpm).
   x is the right edge Roland aligns to (115, or 125 beside the side panel), y the top of
   the BPM (10, or 14 below the status bar). */
void sampleinfo_draw(DrawCtx *ctx, int x, int y, const char *bpm, const void *item)
{
    if (Key_IsHeld(KEY_TEMPO)) {
        Ctx_DrawTextRight(ctx, x, y, bpm);
        return;
    }
    int pad = ITEM_PAD(item);
    int right = x, width = right - LEFT;
    int top = y - 2;

    /* Roland's BPM text without the spaces between the digits ("1 2 0" -> "120", "- - -") */
    char num[16];
    int n = 0;
    for (int i = 0; bpm[i] && n < (int)sizeof num - 1; i++)
        if (bpm[i] != ' ')
            num[n++] = bpm[i];
    num[n] = 0;
    int empty = n == 0 || num[0] == '-';

    /* line 1: the name, in the largest font it fits */
    char name[24];
    pad_name(pad, name);
    int font = name_fonts[0][0], h = name_fonts[0][1];
    for (unsigned i = 0; i < sizeof name_fonts / sizeof name_fonts[0]; i++) {
        font = name_fonts[i][0];
        h = name_fonts[i][1];
        if (text_width(ctx, font, name) <= width)
            break;
    }
    n = slen(name);
    while (n > 1 && text_width_n(ctx, font, name, n) > width)
        name[--n] = 0;                          /* even the smallest font is too wide */
    Ctx_SetFont(ctx, font);
    Ctx_DrawText(ctx, LEFT, top, name);
    int yy = top + (h > 12 ? h : 12) + 2;      /* layout 2: name 12..25, BPM 28..40, columns 44..57 */

    /* line 2: BPM */
    Ctx_SetFont(ctx, FONT_S2);
    int after = Ctx_DrawText(ctx, LEFT, yy, empty ? "---" : num);
    Ctx_SetFont(ctx, FONT_P);
    Ctx_DrawText(ctx, after + 3, yy + 6, "BPM");
    yy += 13 + 3;

    /* lines 3 and 4: SPEED, PITCH, VOLUME in three columns, in the order of the CTRL 1-3
       knobs above the screen (patch sample-knobs turns them into these) */
    if (!empty && yy + 6 + 1 + 7 <= LIMIT) {
        char sv[12], pv[12], vv[12];
        if (Param_Get(PARAM_STORE, P_TEMPO_SYNC, pad))
            put_str(sv, "SYNC");
        else
            put_str(put_hundredths(sv, Param_Get(PARAM_STORE, P_SPEED, pad), 1, 0), "%");
        int cents = Param_Get(PARAM_STORE, P_VINYL, pad) == 1
                        ? speed_cents(Param_Get(PARAM_STORE, P_SPEED, pad))   /* pitch goes with speed */
                        : Param_Get(PARAM_STORE, P_PITCH, pad) * 100 + Param_Get(PARAM_STORE, P_FINE, pad);
        put_hundredths(pv, cents, 2, 1);
        put_uint(vv, (unsigned)Param_Get(PARAM_STORE, P_VOLUME, pad));

        static const char *const labels[3] = {"SPEED", "PITCH", "VOL"};
        const char *values[3] = {sv, pv, vv};
        for (int i = 0; i < 3; i++) {
            int cx = LEFT + width * (2 * i + 1) / 6;
            Ctx_SetFont(ctx, FONT_TINY);
            Ctx_DrawTextCentred(ctx, cx, yy, labels[i]);
            Ctx_SetFont(ctx, FONT_P);
            Ctx_DrawTextCentred(ctx, cx, yy + 7, values[i]);
        }
    }
    Ctx_SetFont(ctx, FONT_BIG);                 /* as Roland left it */
}

/* ---- CTRL 1-3 on the main screen (patch "sample-knobs") ----
 *
 * Stock: on the main screen (vt_TopScreen slot 0xE4, TopScreen_Knob) the three knobs open the
 * effect display of the selected bus and set the effect's parameters (FUN_800CC030), if that
 * bus has an effect on. hook_top_knob replaces the slot: on the plain main screen they set the
 * selected pad's SPEED, PITCH and VOLUME, as on the pitch/speed panel (FUN_800F8DB8, value
 * mapping FUN_800F9120, setters FUN_800F78F0), with SHIFT as there too: speed hundredths,
 * FINE, PAN. Roland's code still runs when an effect edit item is open on the page
 * (Page_HasEfxEdit) and in the other modes of the screen (pick store 0x5D != 0). The effect
 * display (page 74) has its own knob handling and is not affected.
 *
 * The knobs are absolute (0..127). Unlike the panel, which waits until a knob reaches the
 * value ("pickup"), a turn sets the value at once ("jump"): the first device test found pickup
 * unreliable to play (it seemed to drop turns away from the value). A knob at rest for
 * KNOB_REST_MS must move KNOB_START steps before it counts, against pot jitter.
 */
#include "ram.h"

#define PICK_STORE ((void *)IMP(g_pick_store))
#define PickStore_Get ((int (*)(void *, int, int))IMP(PickStore_Get))
#define PAD_STORE ((void *)IMP(g_pad_store))
#define PadStore_Get ((int (*)(void *, int, int))IMP(PadStore_Get))
#define PadStore_Set ((void (*)(void *, int, int, int))IMP(PadStore_Set))
#define TopScreen_Knob ((int (*)(void *, int, int))IMP(TopScreen_Knob))
#define Page_HasEfxEdit ((int (*)(void *))IMP(Page_HasEfxEdit))
#define PadParam_CopyToLinked ((void (*)(void *, int, int, int))IMP(PadParam_CopyToLinked))
#define Panel_RequestRedraw ((void (*)(void *))IMP(Panel_RequestRedraw))

#define REG(a) (*(volatile int32_t *)(a))
#define KNOB_MAGIC_REG REG(KNOB_RAM)
#define KNOB_MAGIC 0x4B4E4F32                   /* "KNO2" (v1 kept pickup state here) */
#define KNOB_POS(k)  REG(KNOB_RAM + 4 + 8 * (k))        /* last position taken, knobs 0..2 */
#define KNOB_TIME(k) REG(KNOB_RAM + 8 + 8 * (k))        /* when, in ms */
#define SYS_TIME_MS ((uint32_t)REG(IMP(g_sys_time_ms)))  /* low word */
#define KNOB_REST_MS 500        /* after this long without a turn, a knob is resting */
#define KNOB_START 2            /* steps a resting knob must move: pot jitter is +-1 */

#define KEY_SHIFT 0x2A
#define P_CHROMATIC 0xBF
#define P_PAN 0x78
#define TOP_MAIN_ITEM(page) (*(void **)((uint8_t *)(page) + 0x1A6C))  /* TopScreen_BuildLayout's first item */

/* SPEED (x 100) for VINYL's pitch -12..+7: 10000 * 2^(semi / 12) */
static const uint16_t vinyl_speed[20] = {
    5000, 5297, 5612, 5946, 6300, 6674, 7071, 7492, 7937, 8409,
    8909, 9439, 10000, 10595, 11225, 11892, 12599, 13348, 14142, 14983,
};

/* The knob range, 0..127. Volatile so that dividing by it stays an sdiv: gcc's reciprocal
   for / 127 (0x81020409) looks like a Roland address to make_image.py's import check. */
static const volatile int knob_max = 127;

/* The parameter knob 1..3 sets and its value for knob position v, or 0 if it sets nothing */
static int knob_target(int knob, int v, int pad, int *value)
{
    int shift = Key_IsHeld(KEY_SHIFT);
    int synced = PadStore_Get(PAD_STORE, P_TEMPO_SYNC, pad);
    if (knob == 1) {
        if (synced)
            return 0;
        int cur = PadStore_Get(PAD_STORE, P_SPEED, pad);
        *value = shift ? (v * 100 >> 7) + cur / 100 * 100     /* hundredths of a percent */
                       : 5000 + v * 100 / knob_max * 100 + cur % 100;    /* 50..150 % */
        return P_SPEED;
    }
    if (knob == 2) {
        if (Param_Get(PARAM_STORE, P_CHROMATIC, -1) == 1)
            return 0;
        if (Param_Get(PARAM_STORE, P_VINYL, -1) == 1) {
            /* as the panel: pitch and tempo together, written into SPEED */
            if (synced || shift)        /* Roland's SHIFT here fine-tunes from panel state */
                return 0;
            *value = vinyl_speed[v * 19 / knob_max];
            return P_SPEED;
        }
        if (shift) {
            *value = v * 200 / knob_max - 100;
            return P_FINE;
        }
        *value = v * 24 / knob_max - 12;
        return P_PITCH;
    }
    if (shift) {
        *value = v * 102 / knob_max + 13;
        return P_PAN;
    }
    *value = v;
    return P_VOLUME;
}

/* vt_TopScreen slot 0xE4: (page, knob 1..3, position 0..127) */
int hook_top_knob(void *page, int knob, int v)
{
    if (knob < 1 || knob > 3 || PickStore_Get(PICK_STORE, 0x5D, 0) != 0 || Page_HasEfxEdit(page))
        return TopScreen_Knob(page, knob, v);
    if (KNOB_MAGIC_REG != KNOB_MAGIC) {
        for (int k = 0; k < 3; k++)
            KNOB_POS(k) = -100;                 /* far away: the first turn counts */
        KNOB_MAGIC_REG = KNOB_MAGIC;
    }
    /* Jump: every turn sets the value to the knob's position at once. Only a resting knob
       must move KNOB_START steps first, so that jitter can't change a pad nobody touches. */
    int k = knob - 1;
    uint32_t now = SYS_TIME_MS;
    int moved = v - KNOB_POS(k);
    if (now - (uint32_t)KNOB_TIME(k) > KNOB_REST_MS && moved < KNOB_START && moved > -KNOB_START)
        return 1;
    KNOB_POS(k) = v;
    KNOB_TIME(k) = (int32_t)now;
    int pad = PadStore_Get(PAD_STORE, 0, 0) * 16 + PadStore_Get(PAD_STORE, 1, 0);
    int target, id = knob_target(knob, v, pad, &target);
    if (!id)
        return 1;
    int cur = PadStore_Get(PAD_STORE, id, pad);
    if (target != cur) {
        PadStore_Set(PAD_STORE, id, target, pad);
        PadParam_CopyToLinked(page, id, target, pad);   /* PAD LINK, as the panel does */
        if (TOP_MAIN_ITEM(page))
            Panel_RequestRedraw(TOP_MAIN_ITEM(page));
    }
    return 1;
}
