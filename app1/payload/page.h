/* Custom pages: full screens of our own, built like Roland's (docs/app1/topics/custom-pages.md).
 *
 * A feature describes its page with a const struct cpage and opens it with cpage_open().
 * The page is a real firmware XPage object, so the back stack, EXIT, pop-ups and redraws
 * behave as on any other screen. It borrows the page id CPAGE_HOST_ID: that id's record
 * points at our dispatcher (patch "custom-pages"), which forwards to Roland's page there
 * whenever none of ours is open.
 *
 * Every callback is optional (0). The ctx passed to draw/update is the page's drawing
 * context (full screen, origin 0,0); use the gfx_* functions below on it.
 */
#ifndef PAGE_H
#define PAGE_H

#include <stdint.h>

#define CPAGE_HOST_ID 93        /* a placeholder page nothing compares against */

/* Key codes (message types 5/6). Pads are 0x00..0x0F. Names from Roland's key name table at
   0x802E7458 (one string pointer per code, PAD1 .. SHIFT), which agrees with every code read
   off the device (PATTERN SELECT 14, DEL 1A, REC 1B, COPY 23, effects 2B..30). */
#define KEY_BUS_FX 0x10
#define KEY_HOLD 0x11
#define KEY_EXT_SOURCE 0x12
#define KEY_SUB_PAD 0x13
#define KEY_PATTERN_SELECT 0x14
#define KEY_PATTERN_EDIT 0x15
#define KEY_REC_SETTING 0x16
#define KEY_START_END 0x17
#define KEY_PITCH_SPEED 0x18    /* opens page 4 (TopScreen_HandleKey) */
#define KEY_MARK 0x19
#define KEY_DEL 0x1A
#define KEY_REC 0x1B
#define KEY_RESAMPLE 0x1C
#define KEY_BPM_SYNC 0x1D       /* the sample mode row; TopScreen_HandleKey sets pad params */
#define KEY_GATE 0x1E           /*   0x6E (BPM SYNC), 0x6A (GATE), 0x6B/0x75 (LOOP), */
#define KEY_LOOP 0x1F           /*   0x75 bit 0 (REVERSE; SHIFT: pad mute), */
#define KEY_REVERSE 0x20        /*   ROLL: 0x91 on release, SHIFT: the roll rate 0x7B */
#define KEY_ROLL 0x21
#define KEY_EXIT 0x22
#define KEY_COPY 0x23
#define KEY_REMAIN 0x24         /* also changes what the effect buttons do (EfxButton) */
#define KEY_BANK_A 0x25         /* .. BANK E 0x29 */
#define KEY_BANK_B 0x26
#define KEY_BANK_C 0x27
#define KEY_BANK_E 0x29
#define KEY_SHIFT 0x2A
#define KEY_EFFECT_1 0x2B       /* .. 0x30, the six effect buttons */
#define KEY_EFFECT_6 0x30       /* MFX */
#define KEY_VALUE_PRESS 0x31
#define KEY_WHEEL_DOWN 0x3F     /* VALUE wheel, as keys (as the chromatic page reads it) */
#define KEY_WHEEL_UP 0x40

typedef struct cpage_ctx cpage_ctx;     /* Roland's drawing context, opaque */

struct cpage {
    void (*open)(void);                 /* the page was built (before the first draw) */
    void (*close)(void);                /* the page is going away */
    void (*draw)(cpage_ctx *ctx);       /* draw everything; the screen is cleared first */
    void (*tick)(int ms);               /* every tick_ms (default 50) */
    int (*key_down)(int key);           /* return 1 if handled; unhandled EXIT goes back */
    int (*key_up)(int key);
    int (*encoder)(int index, int delta);   /* turn of an encoder; index 0 = VALUE */
    int (*pad)(void *page, int down, int pad, int velocity);   /* 0 = the pads do nothing */
    void (*knob)(int knob, int value);      /* CTRL 1..3, position 0..127 */
    int tick_ms;                        /* 0 = Roland's 50 ms */
};

/* Open a page (from a key handler or tick; the switch happens on the next UI pass). */
void cpage_open(const struct cpage *page);
/* Close the open page: back to the screen it was opened from. */
void cpage_close(void);
/* Ask for a draw() of the open page; it runs on the UI task, at most once per request. */
void cpage_redraw(void);
/* The page that is open and showing, or 0. */
const struct cpage *cpage_current(void);
/* Its XPage object, for Roland functions that take a page. */
/* The page that is open or will come back when the page on top of it goes back (0 = none) */
const struct cpage *cpage_requested(void);
void *cpage_object(void);
/* Count as user activity, as a key press does: restarts the screen saver's countdown and
   ends the saver if it's showing. For pages with live content and no keys pressed (the saver
   draws over the page and the two would fight). */
void cpage_user_activity(void);

/* Drawing. The display is 128 x 64, one bit per pixel; rectangles are inclusive. */
#define GFX_W 128
#define GFX_H 64
#define GFX_ON 0xFFFFFFu        /* RGB: the surfaces map colours to on/off by brightness */
#define GFX_OFF 0x000000u

/* Roland's fonts (table at 0x80249A68), with cell width x height. */
enum {
    FONT_S = 0,         /*  6 x 7  */
    FONT_SS1 = 2,       /* 11 x 12 */
    FONT_BB1 = 3,       /* 12 x 14 */
    FONT_L1 = 5,        /* 21 x 21 */
    FONT_L3 = 7,        /* 18 x 22 */
    FONT_P = 14,        /*  6 x 7  */
    FONT_PBOLD = 15,    /*  9 x 9  */
    FONT_S2 = 19,       /* 12 x 13 */
    FONT_7SEG = 25,     /* 34 x 48, characters 0..58: digits and a few signs */
    FONT_3X5 = 29,      /* tiny */
};

void gfx_color(cpage_ctx *ctx, uint32_t rgb);
void gfx_font(cpage_ctx *ctx, int font);
void gfx_fill(cpage_ctx *ctx, int x0, int y0, int x1, int y1);
void gfx_frame(cpage_ctx *ctx, int x0, int y0, int x1, int y1);
void gfx_line(cpage_ctx *ctx, int x0, int y0, int x1, int y1);
void gfx_clear(cpage_ctx *ctx);                 /* all off, colour back to GFX_ON */
int gfx_text(cpage_ctx *ctx, int x, int y, const char *s);     /* returns the x after it */
void gfx_text_centred(cpage_ctx *ctx, int cx, int y, const char *s);
void gfx_text_right(cpage_ctx *ctx, int x, int y, const char *s);

#endif
