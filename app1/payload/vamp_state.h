/* Vamp's looper: state and interfaces (docs/app1/topics/vamp.md). C version of
 * app1/proto/vamp/engine.py (vamp_engine.c) and detect.py (vamp_find.c); both also compile on the
 * PC, where proto/vamp/test_c.py compares them with the Python code.
 *
 * Who runs what on the SP:
 *   audio interrupt   hook_seq_clock: counts `clock`, wakes SMPL_TASK (vamp.c)
 *   SMPL_TASK (6)     everything in vamp_engine.c, after Roland's handler: the task that also
 *                     gets every pad press, so input and playback need no locks
 *   panel task (29)   vamp_find_poll, the slow recognition, on a copy of the notes; the pages
 * The panel task only writes cmd_*, *_asked, want_*, plan (until plan_for says whose it is) and,
 * while found_ready is 0, `found`.
 */
#ifndef VAMP_STATE_H
#define VAMP_STATE_H

#include <stdint.h>

#define TK_PER_S 24000                  /* time unit: Roland's sequencer clock, 32 per 64 audio frames */
#define TK(s) ((int32_t)((s) * TK_PER_S + 0.5f))
#define MAX_BARS 16
#define MAX_NOTES 448                   /* in the whole loop */
#define MAX_HIST 128                    /* played before the loop starts */
#define MAX_OFFS 48
#define MAX_HELD 16
#define TRACKS 5                        /* SHIFT + BANK A..E */
#define PLAIN 0xFF                      /* `note` of an ordinary pad; else chromatic note byte, 7 bits */
#define PAD_REST 0xFE                   /* `pad` of a rest (SUB PAD in RESTS): heard for the timing, never played */
enum { MODE_TWICE, MODE_ONCE, MODE_RESTS, MODES };      /* record modes (once, want_once) */
#define UNDO_BYTES (48 * 1024)          /* vamp_undo.c's journal */
#define TAKE_ANY 0x7FFFFFFF             /* take_cycle: the open take takes every note */
enum { EDIT_MOVE = 1, EDIT_DELETE, EDIT_DUPLICATE, EDIT_REVERSE, EDIT_LENGTH, EDIT_PHASE };  /* sequence
                                           edit, on a bar. LENGTH: dir = its new number of beats; PHASE: its
                                           notes a step later (dir 1) or earlier, round the bar */
#define MAX_BEATS 16                    /* LENGTH: beats in a bar */

struct vnote {                          /* a note of the loop */
    int32_t pos, dur;                   /* pos: raw, pulled to the grid by the quantize strength */
    int32_t raw;                        /* as played; notes of one step share it */
    int32_t done;                       /* last pass in which it was played (or left to the player) */
    int32_t by;                         /* last pass in which the player played it */
    uint8_t pad, note, vel;
    uint8_t bar : 5, finer : 2;        /* finer: this many times the riff's grid */
};

/* A track: its chain of bars and their notes. While looping every track has at least one bar;
   one without notes is empty and takes what is played into it. */
struct vtrack {
    volatile int32_t bars;              /* bars in the chain (a bar: one letter) */
    int32_t length, beats, per_beat, t0;   /* its own: a bar's length in its meter (beats x the tempo), its beats, steps
                                           per beat; t0: a beat 1 of it, on a beat of the others */
    int32_t n, first;                   /* notes; the pass in which bar 0 plays */
    int32_t usual, tol;                 /* usual and smallest spacing of its steps (take_over) */
    uint8_t quant, swing, grid;         /* its own: QUANT 0..100 %, SWING 50..75 %, GRID (GRID_*) */
    volatile uint8_t full;
    uint8_t letters[MAX_BARS];         /* 0 = A */
    uint8_t lbeats[MAX_BARS];          /* by letter: its bars' beats (LENGTH); 0 = `beats` */
    struct vnote notes[MAX_NOTES];
};

struct vheard {                         /* a note the player played */
    int32_t t, dur;                     /* dur -1: still held */
    uint8_t pad, note, vel, unused;
};

struct vfound {                         /* the recognizer's result */
    int32_t length, one;                /* one: time of the latest beat 1 */
    int32_t beats, n;
    uint32_t heard;                     /* heard_count of the notes it looked at */
    struct { int32_t pos; uint8_t pad, note, vel, unused; } notes[MAX_HIST];
};

struct vplan {                          /* ONCE: what the riff played so far would become */
    int32_t length, beats, meter;       /* beats 0: no idea */
};

struct vsearch {                        /* the panel task's search for that, done in slices */
    uint32_t asked;                     /* the plan it works on */
    float beat, cost;                   /* the next beat length to try, 0 = start; the best so far */
    struct vplan best;
};

struct vamp {
    volatile int32_t clock;
    volatile uint8_t cmd_start, cmd_stop, cmd_clear;  /* cmd_clear: 1 + track, or CLEAR_ALL */
    volatile uint8_t forget_asked;      /* START/END: forget what the listener heard */
    uint8_t forget_done;
    volatile uint8_t del_asked, del_pad, del_note;  /* DEL + pad on Vamp's page (one at a time) */
    uint8_t del_done;
    volatile uint8_t rest_asked;        /* SUB PAD in RESTS while listening, at rest_t */
    uint8_t rest_done;
    volatile int32_t rest_t;
    volatile uint8_t double_asked, rec_asked, undo_asked;  /* presses so far, written by the panel task */
    uint8_t double_done, rec_done, undo_done;       /* and how many of them are dealt with */
    int16_t offset_before;              /* the panel's: the grid offset before SHIFT + wheel */
    int32_t offset_at;                  /* and when (our clock | 1), 0 = nothing to show */
    uint8_t showing;                    /* what offset_tick shows: SHOW_TRANSPOSE or SHOW_ROOT */
    uint8_t chrom_on;
    volatile uint8_t want_rec;          /* the REC setting's OFF or not (the panel's); rec_asked follows */                   /* the panel's: Vamp turned Chromatic Mode on (to turn it off when it ends) */
    uint32_t swallowed[3];              /* keys whose press vamp_ui_message swallowed: their release too */
    volatile uint8_t pause_asked;       /* SHIFT + HOLD presses (panel task) */
    uint8_t pause_done, paused;         /* paused: the loop stands still at paused_at (SMPL_TASK's) */
    int32_t paused_at;

    /* settings; kept when the loop is cleared. want_*: from the knobs, the others in use */
    volatile uint8_t want_once, want_meter, want_quant, chords;
    uint8_t once, meter;                /* once: MODE_*; meter 0 = AUTO, 3, 4 */
    volatile uint8_t want_swing;        /* CTRL 1 on a track with notes: 50 (straight) .. 75 % */
    volatile uint8_t want_grid;         /* CTRL 2: GRID_AUTO or one of Roland's quantize grids */
    /* want_quant, want_swing and want_grid are the selected track's; the engine keeps them in
       the track (tr->quant ...) and loads them back when another track is selected */

    /* listening */
    struct vheard heard[MAX_HIST];
    volatile int32_t heard_n;
    volatile uint32_t heard_count;      /* ever; also changes when the loop is cleared */
    volatile uint32_t looked_at;        /* heard_count vamp_find_poll has already dealt with */
    volatile uint32_t found_ready;
    struct vfound found;
    volatile uint32_t plan_asked, plan_for;         /* a plan is wanted; the one plan answers */
    struct vplan plan;
    struct vsearch search;
    volatile int32_t released;          /* when a pad last came up */
    volatile uint8_t bare;              /* the loop is still just the riff played ONCE */

    /* the loop: the tempo is the same for every track, length and meter are each track's own;
       looping 0: still listening for the first */
    volatile uint8_t looping;
    int32_t beat;                       /* the tempo: ticks per beat */
    int32_t anchor;                     /* a beat 1 of the first loop: every track starts on its beats */
    int32_t lead, along;
    volatile uint8_t recording;
    volatile uint8_t track;             /* the selected one: T */
    volatile uint8_t want_track;        /* SHIFT + BANK, from the panel task */
    volatile uint8_t muted;             /* a bit per track; the panel task's */
    int32_t popup_at;                   /* the panel's: our clock when a pop-up opened, 0 = none */
    volatile int16_t bend;              /* the panel's: pitch bend on the chromatic page, cents */
    int32_t bend_at;                    /* the panel's: our clock at the wheel's last turn */
    struct vtrack tracks[TRACKS];
    int32_t offs_n, held_n;
    struct { int32_t t; uint8_t pad, note; } offs[MAX_OFFS];    /* note-offs to come */
    struct { int32_t t; int16_t i; uint8_t pad, note; } held[MAX_HELD];   /* new notes still held */

    struct vheard copy[MAX_HIST];       /* vamp_find_poll's working copy */

    /* sequence edit: the panel task asks (one at a time), SMPL_TASK does it (vamp_edit) */
    volatile uint8_t edit_asked, edit_op, edit_bar;
    volatile int8_t edit_dir;           /* MOVE, PHASE: -1 left, 1 right; LENGTH: the new number of beats */
    uint8_t edit_done;
    uint8_t sel_on, sel, menu, item;    /* the panel task's: a bar selected; its menu, moving it, LENGTH */
    uint8_t want_beats;                 /* the panel task's: LENGTH being chosen */
    uint8_t wheel_keys;                 /* the wheel came as keys 0x3F/0x40: ignore it as an encoder */
    uint8_t shift_lit;                  /* the panel's: BANK lights show the tracks (SHIFT held) */
    uint32_t passed[3];                 /* the panel's: keys whose press went to the top screen's handler */
    uint8_t popup_up;                   /* the panel's: one of Roland's pop-ups was showing (anyone's) */
    uint8_t efx_open;                   /* the panel's: Roland's effect display was on Vamp's page */
    volatile uint8_t del_alone;         /* DEL is down and nothing else was pressed with it (yet) */
    const char *toast;                  /* the panel's: a small message over Vamp's page, */
    char toast_text[24];                /* its text, copied: made-up texts live on the stack */
    int32_t toast_at;                   /* since this clock (0 = none) */

    /* undo (vamp_undo.c): a ring of snapshots of the loop */
    volatile uint32_t undo_n;           /* entries; read by the panel task for its pop-up */
    uint32_t undo_head, undo_used;      /* the oldest entry's start; bytes in use */
    int32_t take_cycle;                 /* the cycle of the loop the open take belongs to */
    uint8_t take_open;                  /* notes played now join the last snapshot's take */
    uint8_t undo_buf[UNDO_BYTES];
};

#define T (&V->tracks[V->track])        /* the selected track */
#define CLEAR_ALL 0x80                  /* cmd_clear: every track and the tempo */
/* GRID: AUTO is the riff's own grid (the steps per beat the recognizer found, finer per note); the others are
   the grids of Roland's pattern quantize (QTIZE RESO), named as Roland shows them: 8.3 = 8th triplets */
enum { GRID_AUTO, GRID_4, GRID_4T, GRID_8, GRID_8T, GRID_16, GRID_16T, GRID_32, GRIDS };

#ifdef VAMP_HOST
extern struct vamp vamp_state;
#define V (&vamp_state)
#else
#include "ram.h"
#define V ((struct vamp *)VAMP_LOOP_RAM)
_Static_assert(sizeof(struct vamp) <= VAMP_LOOP_RAM_SIZE, "struct vamp doesn't fit VAMP_LOOP_RAM");
#endif

/* The selected track listens for its riff: before the first loop, and on an empty track of one bar
   while others loop (it gets its own length, on the running beat). */
/* The loop's time: the clock, or where it stopped while paused */
static inline int32_t vamp_loop_now(void)
{
    return V->paused ? V->paused_at : V->clock;
}
static inline int vamp_listening(void)
{
    return !V->looping || (T->n == 0 && T->bars == 1);
}
/* The tempo a riff must keep: V->beat while another track has notes, else 0 (it sets the tempo) */
static inline int32_t vamp_fixed_beat(void)
{
    for (int k = 0; V->looping && k < TRACKS; k++)
        if (k != V->track && V->tracks[k].n)
            return V->beat;
    return 0;
}

/* vamp_engine.c; call from SMPL_TASK only */
void vamp_reset(int flush);             /* flush: end the notes that are sounding */
int vamp_delete_key(int pad, int note);  /* DEL + pad: its notes leave the selected track */
void vamp_note(int32_t t, int on, int pad, int note, int vel);
void vamp_double(int32_t now);
void vamp_tick_engine(int32_t now);
void vamp_defaults(void);               /* the settings at power-on */
int32_t vamp_starts_in(int32_t now);    /* ONCE: time until the planned loop starts */
int vamp_pass(int32_t now);             /* the selected track's pass number, also for the display */
int32_t vamp_snap(int32_t raw, int finer);      /* where a note plays: QUANT and SWING */
void vamp_resync(int32_t now);          /* after the notes changed: what is due now counts as played */
int vamp_edit(int op, int bar, int dir, int32_t now);  /* sequence edit; 0: not possible */
int vamp_bar_now(int k, int32_t t, int32_t *into);     /* track k's bar at t (and how far into it) */
int32_t vamp_bar_len(int k, int bar);  /* its length (ticks) */
int32_t vamp_bars_before(int k, int bar);
int vamp_bar_beats(int k, int bar);
void vamp_track_empty(int k);           /* track k: one bar, no notes */
/* vamp_undo.c; SMPL_TASK */
void vamp_undo_clear(void);
void vamp_undo_save(void);              /* before an edit */
void vamp_undo_take(int32_t t);         /* before a note played into the loop */
void vamp_undo_join(void);              /* the last two saves are one step of undo */
int vamp_undo(int32_t now);             /* 0: nothing to undo */
/* vamp_find.c; panel task */
void vamp_find_poll(int32_t now);
/* supplied by vamp.c (by the test on the PC) */
void vamp_send(int on, int pad, int note, int vel);

/* small maths, the payload has no libm (vamp_find.c) */
static inline int ifloor(float x)
{
    int i = (int)x;
    return i - (x < (float)i);
}
static inline int iround(float x) { return ifloor(x + 0.5f); }
static inline float absf(float x) { return x < 0 ? -x : x; }
static inline int32_t absi(int32_t x) { return x < 0 ? -x : x; }
static inline int32_t mini(int32_t a, int32_t b) { return a < b ? a : b; }
static inline int32_t maxi(int32_t a, int32_t b) { return a > b ? a : b; }
float vamp_sin(float x);
float vamp_atan2(float y, float x);

#endif
