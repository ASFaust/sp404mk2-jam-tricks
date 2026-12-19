/* Vamp's loop: what engine.py does (its comments say why), in integer time. Three rules:
 * a riff played twice loops; what is played over it goes in; only x2 makes it longer.
 * New against engine.py: notes have a pad and a velocity, and SINGLE replaces only chromatic
 * notes of the same pad; ordinary pads always join. The raw timing is kept, so that the quantize
 * strength can change while it plays.
 */
#include "vamp_state.h"

#define GRACE TK(0.06f)                 /* the loop waits this long for a player who plays along */
#define REST_GRACE TK(0.08f)            /* RESTS: a note this late on the bar line still continues the riff */
#define CHORD_GAP TK(0.05f)
#define LONG_AGO (-0x40000000)

static int same_key(int pad, int note, int pad2, int note2)
{
    return pad == pad2 && note == note2;
}

static void off_remove(int i)
{
    V->offs_n--;
    V->offs[i] = V->offs[V->offs_n];
}

static void silence(int pad, int note)
{
    for (int i = 0; i < V->offs_n; i++)
        if (same_key(V->offs[i].pad, V->offs[i].note, pad, note)) {
            off_remove(i);
            vamp_send(0, pad, note, 0);
            return;
        }
}

void vamp_reset(int flush)
{
    if (flush)
        while (V->offs_n > 0) {
            int pad = V->offs[0].pad, note = V->offs[0].note;
            off_remove(0);
            vamp_send(0, pad, note, 0);
        }
    V->offs_n = V->held_n = 0;
    for (int k = 0; k < TRACKS; k++) {
        V->tracks[k].cells = V->tracks[k].n = 0;
        V->tracks[k].full = 0;
        V->tracks[k].quant = V->want_quant;     /* every track starts with what the knobs show */
        V->tracks[k].swing = V->want_swing;
        V->tracks[k].grid = V->want_grid;
    }
    V->looping = 0;
    V->beat = 0;
    V->muted = 0;                       /* was never set: garbage after power-on silenced tracks */
    V->track = V->want_track = 0;
    V->heard_n = 0;
    V->heard_count++;
    V->looked_at = V->heard_count;
    V->found_ready = 0;
    V->plan.beats = 0;
    V->plan_for = ++V->plan_asked;      /* nothing to plan */
    V->bare = 0;
    V->recording = 1;
    V->want_rec = 1;
    V->cmd_start = V->cmd_stop = V->cmd_clear = 0;
    V->double_done = V->double_asked;
    V->rec_done = V->rec_asked;
    V->undo_done = V->undo_asked;
    V->edit_done = V->edit_asked;
    V->forget_done = V->forget_asked;
    V->del_done = V->del_asked;
    V->rest_done = V->rest_asked;
    V->take_open = 0;
}

void vamp_defaults(void)
{
    V->once = V->want_once = 0;
    V->meter = V->want_meter = 0;
    V->want_quant = 50;
    V->want_swing = 50;
    V->want_grid = GRID_AUTO;
    V->wheel_keys = 0;
    V->chords = 0;
    V->search.beat = 0;
}

/* Bars of different lengths (LENGTH, the user 2026-12-19): a bar's beats are its letter's
   (lbeats, 0 = the track's own meter). Pass `first` plays bar 0 and starts at t0; the chain of
   cells bars repeats every cycle. */
static int32_t beat_of(const struct vtrack *tr)
{
    return tr->length / (tr->beats > 0 ? tr->beats : 1);
}

static int beats_in(const struct vtrack *tr, int cell)
{
    int b = tr->lbeats[tr->letters[cell] & (MAX_CELLS - 1)];
    return b ? b : tr->beats;
}

static int32_t bar_len(const struct vtrack *tr, int cell)
{
    return beat_of(tr) * beats_in(tr, cell);
}

static int32_t bars_before(const struct vtrack *tr, int cell)
{
    int32_t t = 0;
    for (int i = 0; i < cell; i++)
        t += bar_len(tr, i);
    return t;
}

static int bars(const struct vtrack *tr)    /* none yet (listening): one in the track's meter */
{
    return tr->cells > 0 ? tr->cells : 1;
}

static int32_t cycle_of(const struct vtrack *tr)
{
    int32_t t = bars_before(tr, bars(tr));
    return t > 0 ? t : 1;
}

static int pass_of(const struct vtrack *tr, int32_t t)
{
    int32_t cyc = cycle_of(tr), d = t - tr->t0, q = d / cyc;
    q -= d % cyc < 0;
    int32_t rem = d - q * cyc, acc = 0;
    int m = 0;
    while (m < bars(tr) - 1 && acc + bar_len(tr, m) <= rem)
        acc += bar_len(tr, m++);
    return tr->first + q * bars(tr) + m;
}

int vamp_pass(int32_t t)
{
    return pass_of(T, t);
}

static int cell_in(const struct vtrack *tr, int c)
{
    int n = tr->cells, r = (c - tr->first) % n;
    return r < 0 ? r + n : r;
}

static int cell_of(int c)
{
    return cell_in(T, c);
}

static int32_t bar_start(const struct vtrack *tr, int c)
{
    int n = bars(tr), r = c - tr->first, q = r / n;
    q -= r % n < 0;
    return tr->t0 + q * cycle_of(tr) + bars_before(tr, r - q * n);
}

/* Past its bar's end (LENGTH made the bar shorter): kept, but not played until it is longer again.
   A note an eighth of a beat early on the new end counts as past it (it would land on the next bar's
   downbeat); bars of the track's own meter or longer hide nothing. */
static int hidden(const struct vtrack *tr, const struct vnote *n)
{
    int32_t len = bar_len(tr, n->cell);
    return len < tr->length && n->raw >= len - beat_of(tr) / 8;
}

static int32_t due_in(const struct vtrack *tr, int c, const struct vnote *n)
{
    return bar_start(tr, c) + n->pos;
}

static int32_t due(int c, const struct vnote *n)
{
    return due_in(T, c, n);
}

/* For the page (panel task): track k's bar that plays at t, how far into it, and the bars' sizes */
int vamp_bar_now(int k, int32_t t, int32_t *into)
{
    const struct vtrack *tr = &V->tracks[k];
    int c = pass_of(tr, t);
    if (into)
        *into = t - bar_start(tr, c);
    return cell_in(tr, c);
}

int32_t vamp_bar_len(int k, int cell) { return bar_len(&V->tracks[k], cell); }
int32_t vamp_bars_before(int k, int cell) { return bars_before(&V->tracks[k], cell); }
int vamp_bar_beats(int k, int cell) { return beats_in(&V->tracks[k], cell); }

static void note_remove(int i)
{
    int last = --T->n;
    T->notes[i] = T->notes[last];
    for (int k = 0; k < V->held_n; k++) {
        if (V->held[k].i == i)
            V->held[k].i = -1;
        else if (V->held[k].i == last)
            V->held[k].i = (int16_t)i;
    }
}

/* --- take over --- */

static float root(float x)
{
#ifdef VAMP_HOST
    return __builtin_sqrtf(x);
#else
    __asm__("vsqrt.f32 %0, %0" : "+t"(x));
    return x;
#endif
}

/* The steps per beat (T->parts) and where the grid lies (returned). fixed: the grid must lie here
   (a new track on the running beat); else it is found. */
static int32_t find_grid(const struct vfound *f, int fixed, int32_t at)
{
    const float pi2 = 6.2831853f;
    float beat = (float)T->length / (float)T->beats;
    for (T->parts = 1; T->parts <= 4; T->parts++) {
        float step = beat / (float)T->parts, s = 0, c = 0, sum = 0;
        for (int i = 0; i < f->n; i++) {
            float a = pi2 * (float)f->notes[i].pos / step;
            s += vamp_sin(a);
            c += vamp_sin(a + pi2 / 4);
        }
        float shift = fixed ? (float)at : step / pi2 * vamp_atan2(s, c);
        for (int i = 0; i < f->n; i++) {
            float x = (float)f->notes[i].pos - shift;
            float e = x - step * (float)iround(x / step);
            sum += e * e;
        }
        float limit = 0.2f * step < 0.035f * TK_PER_S ? 0.2f * step : 0.035f * TK_PER_S;
        if (root(sum / (float)f->n) < limit)
            return fixed ? at : iround(shift);
    }
    T->parts = 4;
    return fixed ? at : 0;
}

/* Steps per beat of the explicit grids, as num / den (GRID_AUTO: 0) */
static const uint8_t grid_num[GRIDS] = {0, 1, 3, 2, 3, 4, 6, 8};
static const uint8_t grid_den[GRIDS] = {1, 1, 2, 1, 1, 1, 1, 1};

/* The selected track's grid step for a note of that fineness */
static float grid_step(int finer)
{
    int g = T->grid < GRIDS ? T->grid : GRID_AUTO;
    if (g == GRID_AUTO)
        return (float)T->length / (float)(T->beats * T->parts * finer);
    return (float)T->length * (float)grid_den[g] / (float)(T->beats * grid_num[g]);
}

/* Where a note of the selected track plays: its raw position pulled to the straight grid by its
   QUANT, then SWING displaces it by where it lands: a note whose grid step is every second step of
   8ths (16ths if the riff or the grid is in 16ths or finer) comes later. The grid itself stays
   straight; triplets don't swing. */
int32_t vamp_snap(int32_t pos, int finer)
{
    float step = grid_step(finer);
    float x = (float)pos, lands = (float)iround(x / step) * step;     /* its grid step */
    int32_t at = iround(x + (float)T->quant * 0.01f * (lands - x));
    int g = T->grid;
    int triplet = g == GRID_AUTO ? T->parts == 3 : g == GRID_4T || g == GRID_8T || g == GRID_16T;
    if (T->swing <= 50 || triplet)
        return at;
    int sixteenths = g == GRID_AUTO ? T->parts == 4 : g >= GRID_16;
    float pair = (float)T->length / (float)(T->beats * (sixteenths ? 2 : 1));    /* two swing steps */
    float half = 2.0f * lands / pair;   /* in swing steps; between two (a finer grid): no swing */
    int k = iround(half);
    if ((k & 1) && (float)k - half < 0.01f && half - (float)k < 0.01f)  /* an off-step: 75 % = dotted */
        at += iround((float)(T->swing - 50) * 0.02f * 0.5f * pair);
    return at;
}
#define snap vamp_snap

/* start: beat 1 of the loop (LONG_AGO: as found). Notes due up to `replay` ago still play now (RESTS
   starts after its bar line); older ones count as played. */
/* With the tempo fixed (another track plays): to the nearest beat of the running loop */
static int32_t on_beat(int32_t t)
{
    if (!vamp_fixed_beat())
        return t;
    return V->anchor + iround((float)(t - V->anchor) / (float)V->beat) * V->beat;
}

static void take_over(const struct vfound *f, int32_t now, int32_t start, int32_t replay)
{
    int32_t beat = vamp_fixed_beat();   /* 0: this riff sets the tempo */
    if (!V->looping || T->n == 0)
        vamp_undo_save();               /* undo goes back to listening (on this track) */
    if (beat) {                         /* its own meter, in whole beats of the running tempo */
        T->beats = maxi(1, iround((float)f->length / (float)beat));
    } else {
        T->beats = f->beats;
        V->beat = maxi(1, iround((float)f->length / (float)f->beats));
    }
    T->length = T->beats * V->beat;
    T->t0 = f->one;
    int32_t shift = find_grid(f, beat != 0, beat ? on_beat(f->one) - f->one : 0);
    T->t0 += shift;
    T->first = 0;
    T->n = 0;
    int32_t heard_t0 = T->t0;           /* the riff as it was played */
    if (start != LONG_AGO)              /* ONCE: beat 1 at `start` (already on a beat when fixed) */
        T->t0 = beat ? on_beat(start) : T->t0 + start - f->one;
    if (!beat)
        V->anchor = T->t0;
    int c = vamp_pass(now);
    int32_t last = LONG_AGO;
    for (int i = 0; i < f->n; i++) {    /* sorted by position */
        int32_t raw = f->notes[i].pos - shift, best = TK(0.2f), dur = TK(0.15f);
        for (int k = V->heard_n - 1; k >= 0; k--) {     /* its length: from the riff as played */
            const struct vheard *h = &V->heard[k];
            if (h->dur < 0 || !same_key(h->pad, h->note, f->notes[i].pad, f->notes[i].note))
                continue;
            int32_t d = (h->t - heard_t0 - raw + T->length / 2) % T->length;
            if (d < 0)
                d += T->length;
            d = absi(d - T->length / 2);
            if (d < best) {
                best = d;
                dur = h->dur;
            }
        }
        if (raw - last >= CHORD_GAP)            /* notes of one chord stay together */
            last = raw;
        struct vnote *n = &T->notes[T->n++];
        n->raw = last;
        n->finer = 1;
        n->pos = snap(last, 1);
        n->dur = mini(dur, T->length / 20 * 19);
        n->pad = f->notes[i].pad;
        n->note = f->notes[i].note;
        n->vel = f->notes[i].vel;
        n->cell = 0;
        n->by = LONG_AGO;
        n->done = due(c, n) < now - replay ? c : c - 1;         /* c: the player has just played it */
    }
    /* usual and smallest gap between the steps */
    int32_t gaps[MAX_HIST];
    int g = 0;
    for (int i = 1; i < T->n; i++) {
        int32_t d = T->notes[i].pos - T->notes[i - 1].pos;
        if (d <= TK(0.06f))
            continue;
        int k = g++;
        for (; k > 0 && gaps[k - 1] > d; k--)
            gaps[k] = gaps[k - 1];
        gaps[k] = d;
    }
    if (!g)
        gaps[g++] = TK(0.25f);
    T->usual = gaps[g / 2];
    T->tol = mini(TK(0.1f), gaps[0] * 3 / 10);
    V->lead = 0;
    V->along = start == LONG_AGO ? now : LONG_AGO;      /* ONCE: nobody plays along, start in time */
    V->held_n = 0;
    T->letters[0] = 0;
    for (int i = 0; i < MAX_CELLS; i++)
        T->lbeats[i] = 0;
    T->cells = 1;
    T->full = 0;
    if (!V->looping)                    /* the other tracks: empty, on the same grid */
        for (int k = 0; k < TRACKS; k++)
            if (k != V->track)
                vamp_track_empty(k);
    V->looping = 1;
}

/* An empty track of one part: it listens for a riff of its own (vamp_listening). Until then it has
   the selected track's timing, so that pass numbers work (x2 makes it a chain to play into). */
void vamp_track_empty(int k)
{
    struct vtrack *tr = &V->tracks[k];
    if (k != V->track || !tr->length) {
        tr->length = T->length;
        tr->beats = T->beats;
        tr->parts = T->parts;
        tr->t0 = T->t0;
    }
    tr->n = 0;
    tr->first = 0;
    tr->letters[0] = 0;
    for (int i = 0; i < MAX_CELLS; i++)
        tr->lbeats[i] = 0;
    tr->full = 0;
    tr->usual = T->usual;
    tr->tol = T->tol;
    tr->cells = 1;
}

/* --- playing --- */

static void play(int32_t now)
{
    int32_t wait = now - V->along < T->usual * 3 / 2 + GRACE ? GRACE : 0;
    for (int k = 0; k < TRACKS; k++) {
      const struct vtrack *tr = &V->tracks[k];
      int mute = V->muted >> k & 1;
      if (!tr->n)
          continue;
      int c0 = pass_of(tr, now);
      for (int c = c0 - 1; c <= c0 + 1; c++) {
        int cell = cell_in(tr, c);
        int32_t start = bar_start(tr, c), len = bar_len(tr, cell);     /* once a pass, not a note */
        int32_t cut = len < tr->length ? len - beat_of(tr) / 8 : 0x7FFFFFFF;  /* hidden() */
        for (int i = 0; i < tr->n; i++) {
            struct vnote *n = (struct vnote *)&tr->notes[i];
            if (n->cell != cell || n->done >= c || n->raw >= cut)
                continue;
            int32_t late = now - (start + n->pos);
            if (late < wait)
                continue;
            n->done = c;
            if (late > TK(0.25f) || mute)       /* missed, or not to be heard */
                continue;
            silence(n->pad, n->note);   /* if it still sounds */
            if (V->offs_n == MAX_OFFS)
                silence(V->offs[0].pad, V->offs[0].note);
            vamp_send(1, n->pad, n->note, n->vel);
            V->offs[V->offs_n].t = now + n->dur;
            V->offs[V->offs_n].pad = n->pad;
            V->offs[V->offs_n].note = n->note;
            V->offs_n++;
        }
      }
    }
}

/* --- playing over it --- */

static int cell_notes(int cell, uint16_t *list)
{
    int n = 0;
    for (int i = 0; i < T->n; i++)
        if (T->notes[i].cell == cell)
            list[n++] = (uint16_t)i;
    return n;
}

static int all_in(const uint16_t *a, const uint16_t *b, int n)
{
    for (int i = 0; i < n; i++) {
        const struct vnote *x = &T->notes[a[i]];
        int hit = 0;
        for (int k = 0; k < n && !hit; k++) {
            const struct vnote *y = &T->notes[b[k]];
            hit = same_key(x->pad, x->note, y->pad, y->note) && absi(x->pos - y->pos) < T->tol * 3 / 2;
        }
        if (!hit)
            return 0;
    }
    return 1;
}

/* Bar i is the same as another (same notes, same beats): it takes that one's letter */
static int same_as_other(int i)
{
    uint16_t mine[MAX_NOTES], list[MAX_NOTES];
    int n = cell_notes(i, mine), beats = beats_in(T, i);
    for (int j = 0; j < T->cells; j++)
        if (j != i && beats_in(T, j) == beats && cell_notes(j, list) == n && all_in(mine, list, n)
                && all_in(list, mine, n)) {
            T->letters[i] = T->letters[j];
            return 1;
        }
    return 0;
}

static uint32_t letters_but(int i)
{
    uint32_t rest = 0;
    for (int j = 0; j < T->cells; j++)
        if (j != i)
            rest |= 1u << T->letters[j];
    return rest;
}

static int free_letter(uint32_t rest)
{
    int x = 1;
    while (rest >> x & 1)
        x++;
    return x;
}

/* LENGTH: bar i alone gets `beats` (the user, 2026-12-19: like REVERSE, only the selected bar);
   if others share its letter, it gets a letter of its own, or that of a bar it now equals */
static void set_beats(int i, int beats)
{
    uint32_t rest = letters_but(i);
    int letter = T->letters[i] & (MAX_CELLS - 1);
    if (rest >> letter & 1) {
        letter = free_letter(rest);
        T->letters[i] = (uint8_t)letter;
    }
    T->lbeats[letter] = (uint8_t)(beats == T->beats ? 0 : beats);
    if (same_as_other(i))
        T->lbeats[letter] = 0;          /* the letter it had isn't used any more */
}

static void rename_cell(int i)
{
    if (T->cells == 1)
        return;                         /* the only riff there is stays A */
    uint32_t rest = letters_but(i);
    int beats = beats_in(T, i);
    if (same_as_other(i))
        return;
    if (T->letters[i] == 0 || (rest >> T->letters[i] & 1)) {
        int x = free_letter(rest);
        T->letters[i] = (uint8_t)x;
        T->lbeats[x & (MAX_CELLS - 1)] = (uint8_t)(beats == T->beats ? 0 : beats);
    }
}

static void over_loop(int32_t t, int pad, int note, int vel)
{
    int c0 = vamp_pass(t);
    int along = t - V->along < T->usual * 5 / 2;
    if (!along)
        V->lead = 0;
    int32_t window = along ? mini(TK(0.2f), T->usual * 4 / 5) : mini(TK(0.1f), T->usual * 2 / 5);

    struct vnote *own = 0, *near = 0;
    int own_c = 0, near_c = c0;
    int32_t own_late = 0, near_late = TK(9.0f);
    for (int c = c0 - 1; c <= c0 + 1; c++) {
        int cell = cell_of(c);
        for (int i = 0; i < T->n; i++) {
            struct vnote *n = &T->notes[i];
            if (n->cell != cell || hidden(T, n))
                continue;
            int32_t late = t - due(c, n);
            if (absi(late) < absi(near_late)) {
                near = n;
                near_late = late;
                near_c = c;
            }
            if (same_key(n->pad, n->note, pad, note) && n->by < c
                    && (!own || absi(late - V->lead) < absi(own_late - V->lead))) {
                own = n;
                own_late = late;
                own_c = c;
            }
        }
    }
    if (own && absi(own_late - V->lead) < window) {     /* the loop's own note */
        V->lead = maxi(-TK(0.2f), mini(TK(0.2f), V->lead + (own_late - V->lead) * 2 / 5));
        V->along = t;
        own->by = own->done = own_c;
        return;
    }

    if (T->n < MAX_NOTES || (!V->chords && note != PLAIN))     /* a full loop changes only by SINGLE */
        vamp_undo_take(t);
    int c = c0;
    int32_t pos, raw;
    int finer;
    if (near && absi(near_late) < T->tol) {             /* on a step of the loop */
        c = near_c;
        pos = near->pos;
        raw = near->raw;
        finer = near->finer;
        if (!V->chords && note != PLAIN)
            for (int i = T->n - 1; i >= 0; i--) {
                struct vnote *x = &T->notes[i];
                if (x->cell == cell_of(c) && x->pad == pad && x->note != PLAIN
                        && absi(x->pos - pos) < CHORD_GAP && x->by != c) {
                    int p = x->pad, q = x->note;
                    note_remove(i);
                    silence(p, q);
                }
            }
    } else {                                            /* between two */
        raw = t - bar_start(T, c0);
        finer = 2;
        pos = snap(raw, finer);
    }
    if (T->n == MAX_NOTES) {
        T->full = 1;
        return;
    }
    struct vnote *n = &T->notes[T->n++];
    V->bare = 0;
    n->pos = pos;
    n->raw = raw;
    n->finer = (uint8_t)(finer & 3);
    n->dur = TK(0.15f);
    n->done = n->by = c;
    n->pad = (uint8_t)pad;
    n->note = (uint8_t)note;
    n->vel = (uint8_t)vel;
    n->cell = (uint8_t)(cell_of(c) & 31);
    if (V->held_n < MAX_HELD) {
        V->held[V->held_n].t = t;
        V->held[V->held_n].i = (int16_t)(T->n - 1);
        V->held[V->held_n].pad = (uint8_t)pad;
        V->held[V->held_n].note = (uint8_t)note;
        V->held_n++;
    }
    rename_cell(cell_of(c));
}

/* --- input --- */

void vamp_note(int32_t t, int on, int pad, int note, int vel)
{
    if (!vamp_listening()) {
        if (on && V->recording)
            over_loop(t, pad, note, vel);
        else if (!on)
            for (int k = 0; k < V->held_n; k++)
                if (same_key(V->held[k].pad, V->held[k].note, pad, note)) {
                    if (V->held[k].i >= 0)
                        T->notes[V->held[k].i].dur = mini(maxi(t - V->held[k].t, TK(0.03f)),
                                                          cycle_of(T) / 20 * 19);
                    V->held[k] = V->held[--V->held_n];
                    break;
                }
        return;
    }
    if (on) {
        if (!V->recording)
            return;
        if (V->heard_n == MAX_HIST) {
            for (int i = 1; i < MAX_HIST; i++)
                V->heard[i - 1] = V->heard[i];
            V->heard_n--;
        }
        struct vheard *h = &V->heard[V->heard_n];
        h->t = t;
        h->dur = -1;
        h->pad = (uint8_t)pad;
        h->note = (uint8_t)note;
        h->vel = (uint8_t)vel;
        V->heard_n++;
        V->heard_count++;
        V->plan_asked++;
    } else {
        for (int i = V->heard_n - 1; i >= 0; i--)
            if (V->heard[i].dur < 0 && same_key(V->heard[i].pad, V->heard[i].note, pad, note)) {
                V->heard[i].dur = t - V->heard[i].t;
                break;
            }
        V->released = t;
        V->plan_asked++;
    }
}

/* After a change to the chain: pass c plays bar `playing`, still from s (where pass c started
   before). If that bar is now shorter than what has played of it, it goes back by whole beats, so
   the beat stays where the other tracks have it. */
static void keep_playing(int c, int playing, int32_t s, int32_t now)
{
    int32_t len = bar_len(T, playing), into = now - s, beat = beat_of(T);
    if (into >= len && beat > 0)
        s += ((into - len) / beat + 1) * beat;
    T->first = c - playing;
    T->t0 = s - bars_before(T, playing);
}

void vamp_double(int32_t now)
{
    if (!V->looping)
        return;
    if (2 * T->cells > MAX_CELLS || 2 * T->n > MAX_NOTES) {
        T->full = 1;
        return;
    }
    vamp_undo_save();
    int c = vamp_pass(now), n = T->n, cells = T->cells, playing = cell_of(c);
    int32_t s = bar_start(T, c);
    for (int i = 0; i < n; i++) {
        T->notes[n + i] = T->notes[i];
        T->notes[n + i].cell = (uint8_t)((T->notes[i].cell + cells) & 31);
    }
    for (int i = 0; i < cells; i++)
        T->letters[cells + i] = T->letters[i];
    T->n = 2 * n;
    T->cells = 2 * cells;
    keep_playing(c, playing, s, now);   /* the pass that plays stays in the first half */
    V->bare = 0;
}

/* --- sequence edit: MOVE, DELETE, DUPLICATE, REVERSE a part of the chain --- */

void vamp_resync(int32_t now)
{
    int c = vamp_pass(now);
    for (int i = 0; i < T->n; i++) {    /* due ones count as played, the rest still comes */
        struct vnote *x = &T->notes[i];
        x->done = c - 2;                /* judged in the passes that play its part: a note can lie */
        for (int q = c - 1; q <= c + 1; q++)    /* a little before or after its own pass */
            if (cell_of(q) == x->cell && due(q, x) < now)
                x->done = q;
        x->by = LONG_AGO;
    }
    V->held_n = 0;                      /* they point at notes that may have moved */
}

/* Part `from` becomes part `to`; those between move up or down by one. */
static void renumber(int from, int to)
{
    int lo = mini(from, to), hi = maxi(from, to), up = to > from ? -1 : 1;
    uint8_t letter = T->letters[from];
    for (int i = 0; i < T->n; i++) {
        int c = T->notes[i].cell;
        if (c == from)
            T->notes[i].cell = (uint8_t)to;
        else if (c >= lo && c <= hi)
            T->notes[i].cell = (uint8_t)(c + up);
    }
    if (to > from)
        for (int i = from; i < to; i++)
            T->letters[i] = T->letters[i + 1];
    else
        for (int i = from; i > to; i--)
            T->letters[i] = T->letters[i - 1];
    T->letters[to] = letter;
}

static int count_cell(int cell)
{
    int k = 0;
    for (int i = 0; i < T->n; i++)
        k += T->notes[i].cell == cell;
    return k;
}

int vamp_edit(int op, int cell, int dir, int32_t now)
{
    int cells = T->cells;
    if (!cells || cell < 0 || cell >= cells)
        return 0;
    int c = vamp_pass(now), playing = cell_of(c);
    int32_t s = bar_start(T, c);
    if (op == EDIT_MOVE) {
        int to = cell + (dir < 0 ? -1 : 1);
        if (to < 0 || to >= cells)
            return 0;
        vamp_undo_save();
        renumber(cell, to);
        /* the part that plays goes on playing, wherever it went */
        playing = playing == cell ? to : playing == to ? cell : playing;
    } else if (op == EDIT_DELETE) {
        if (cells == 1)
            return 0;
        vamp_undo_save();
        for (int i = T->n - 1; i >= 0; i--)
            if (T->notes[i].cell == cell)
                note_remove(i);
        renumber(cell, cells - 1);      /* to the end, then drop it */
        T->cells = --cells;
        if (playing > cell)
            playing--;
        else if (playing == cell)       /* the next part takes over from here */
            playing = cell < cells ? cell : 0;
    } else if (op == EDIT_DUPLICATE) {
        int k = count_cell(cell);
        if (cells == MAX_CELLS || T->n + k > MAX_NOTES)
            return 0;
        vamp_undo_save();
        int n = T->n;
        for (int i = 0; i < n; i++)
            if (T->notes[i].cell == cell) {
                T->notes[T->n] = T->notes[i];
                T->notes[T->n].cell = (uint8_t)cells;   /* at the end for now */
                T->n++;
            }
        T->letters[cells] = T->letters[cell];
        T->cells = ++cells;
        renumber(cells - 1, cell + 1);
        if (playing > cell)
            playing++;
    } else if (op == EDIT_LENGTH) {     /* the bar's beats, and those of every bar with its letter */
        if (dir < 1 || dir > MAX_BEATS || dir == beats_in(T, cell))
            return 0;
        vamp_undo_save();
        set_beats(cell, dir);
    } else if (op == EDIT_PHASE) {      /* the bar's notes one step later (dir 1) or earlier, round the bar */
        vamp_undo_save();
        for (int i = 0; i < T->n; i++) {
            struct vnote *x = &T->notes[i];
            if (x->cell != cell || hidden(T, x))
                continue;
            float step = grid_step(x->finer);
            int steps = iround((float)bar_len(T, cell) / step), by = T->grid == GRID_AUTO ? x->finer : 1;
            int k = iround((float)x->raw / step);
            int32_t off = x->raw - iround((float)k * step);    /* the player's timing stays */
            k = (k + (dir < 0 ? -by : by)) % steps;
            if (k < 0)
                k += steps;
            x->raw = iround((float)k * step) + off;
            x->pos = snap(x->raw, x->finer);
        }
        rename_cell(cell);
    } else if (op == EDIT_REVERSE) {
        vamp_undo_save();
        for (int i = 0; i < T->n; i++) {  /* mirrored on the grid: the last step becomes the first */
            struct vnote *x = &T->notes[i];
            if (x->cell != cell || hidden(T, x))
                continue;
            float step = grid_step(x->finer);
            int steps = iround((float)bar_len(T, cell) / step), back = T->grid == GRID_AUTO ? x->finer : 1;
            int k = iround((float)x->raw / step);
            int32_t off = x->raw - iround((float)k * step);    /* the player's timing stays */
            k = (steps - back - k) % steps;
            if (k < 0)
                k += steps;
            x->raw = iround((float)k * step) + off;
            x->pos = snap(x->raw, x->finer);
        }
        rename_cell(cell);
    } else {
        return 0;
    }
    keep_playing(c, playing, s, now);
    V->bare = 0;
    V->take_open = 0;
    vamp_resync(now);
    return 1;
}

/* --- ONCE: [the riff and its end pause] [one bar of silence] [A] [A] ... --- */

int32_t vamp_starts_in(int32_t now)
{
    const struct vplan *p = &V->plan;
    int32_t silent = V->once == MODE_RESTS ? 0 : p->length / p->beats * p->meter;
    return on_beat(V->heard[0].t) + p->length + silent - now;     /* a new track: on the running beat */
}

/* Loop what was played, with beat 1 at `at`. Rests only gave the timing: they don't go in. */
static void start_once(int32_t at, int32_t now, int32_t replay)
{
    struct vfound *f = &V->found;
    f->length = V->plan.length;
    f->beats = V->plan.beats;
    f->one = V->heard[0].t;
    f->n = 0;
    for (int i = 0; i < V->heard_n; i++) {
        if (V->heard[i].pad == PAD_REST)
            continue;
        f->notes[f->n].pos = V->heard[i].t - f->one;
        f->notes[f->n].pad = V->heard[i].pad;
        f->notes[f->n].note = V->heard[i].note;
        f->notes[f->n].vel = V->heard[i].vel;
        f->n++;
    }
    take_over(f, now, at, replay);
    V->bare = 1;
}

static void wait_for_end(int32_t now)
{
    if (!V->heard_n || V->plan_for != V->plan_asked)
        return;
    if (!V->plan.beats) {
        if (now - V->heard[V->heard_n - 1].t > TK(4.0f)) {      /* a few stray notes: forget them */
            V->heard_n = 0;
            V->heard_count++;
        }
        return;
    }
    int32_t in = vamp_starts_in(now);
    if (V->once == MODE_RESTS) {
        /* No silent bar: the riff ends at the first bar line that passes with nothing on it, neither a
           note nor a rest. A note on it (up to REST_GRACE late) asks for a new plan, so this waits.
           The loop then starts on that bar line, after the fact: what it has missed plays now. */
        if (in <= -REST_GRACE)
            start_once(now + in, now, -in + TK(0.02f));
    } else if (in < TK(0.05f)) {
        start_once(now + in, now, TK(0.02f));
    }
}

/* Still listening: start afresh. */
static void forget(void)
{
    V->heard_n = 0;
    V->heard_count++;
    V->looked_at = V->heard_count;
    V->found_ready = 0;
    V->plan.beats = 0;
    V->plan_asked++;
}

/* DEL + BANK clears that track (cmd_clear = 1 + track), DEL + SHIFT all of them and the tempo
   (CLEAR_ALL). Undo brings them back. Without notes left anywhere, Vamp listens again. */
static void clear(int32_t now)
{
    int all = V->cmd_clear == CLEAR_ALL, which = V->cmd_clear - 1, others = 0, saved = 0;
    V->cmd_clear = 0;
    if (!all && (which < 0 || which >= TRACKS))
        return;
    for (int k = 0; k < TRACKS; k++) {
        const struct vtrack *tr = &V->tracks[k];
        if (!V->looping || (tr->n == 0 && tr->cells == 1))
            continue;
        if (k == which || all) {
            int keep = V->track;
            V->track = (uint8_t)k;
            vamp_undo_save();
            if (saved++)
                vamp_undo_join();       /* one undo brings all of them back */
            V->track = (uint8_t)keep;
        } else if (tr->n) {
            others = 1;
        }
    }
    if (all || !others) {
        int keep = V->track;
        vamp_reset(1);
        if (!all)
            V->track = V->want_track = (uint8_t)keep;
        return;
    }
    vamp_track_empty(which);
    if (which == V->track) {
        V->take_open = 0;
        V->held_n = 0;
        forget();                       /* it listens afresh */
    }
    (void)now;
}

/* DEL + pad: every note of that pad (on the chromatic page: of that note) leaves the selected
   track, as one undo step. Notes still held keep their place. Returns how many went. */
int vamp_delete_key(int pad, int note)
{
    if (!V->looping)
        return 0;
    int hit = 0;
    for (int i = 0; i < T->n; i++)
        hit += same_key(T->notes[i].pad, T->notes[i].note, pad, note);
    if (!hit)
        return 0;
    vamp_undo_save();
    for (int k = 0; k < V->held_n; k++) {      /* their indices after the deletion (counted, not */
        int j = V->held[k].i, gone = 0;         /* in an array: SMPL_TASK's stack is Roland's) */
        if (j < 0)
            continue;
        for (int i = 0; i < j; i++)
            gone += same_key(T->notes[i].pad, T->notes[i].note, pad, note);
        V->held[k].i = (int16_t)(same_key(T->notes[j].pad, T->notes[j].note, pad, note) ? -1 : j - gone);
    }
    int n = 0;
    for (int i = 0; i < T->n; i++)
        if (!same_key(T->notes[i].pad, T->notes[i].note, pad, note))
            T->notes[n++] = T->notes[i];
    T->n = n;
    T->full = 0;
    V->take_open = 0;
    V->bare = 0;
    silence(pad, note);
    return hit;
}

/* SHIFT + BANK. An empty track is already a loop of one part on the common grid. */
static void select_track(int k)
{
    if (k < 0 || k >= TRACKS)
        return;
    V->track = (uint8_t)k;
    V->held_n = 0;
    V->take_open = 0;
    V->bare = 0;                        /* METER corrects only the riff it was played for */
    V->want_quant = T->quant;           /* the knobs now show this track's settings */
    V->want_swing = T->swing;
    V->want_grid = T->grid;
    if (vamp_listening())
        forget();                       /* what was heard belonged to the other track */
}

static void settings(void)
{
    if (T->quant != V->want_quant || T->swing != V->want_swing || T->grid != V->want_grid) {
        T->quant = V->want_quant;               /* the selected track's own */
        T->swing = V->want_swing;
        T->grid = V->want_grid < GRIDS ? V->want_grid : GRID_AUTO;
        for (int i = 0; V->looping && i < T->n; i++)
            T->notes[i].pos = snap(T->notes[i].raw, T->notes[i].finer);
    }
    if (V->once != V->want_once) {
        V->once = V->want_once;
        if (vamp_listening())
            forget();                   /* for ONCE, all that was heard would be the riff */
    }
    if (V->meter != V->want_meter) {            /* also corrects a loop that is still the bare riff */
        V->meter = V->want_meter;
        V->plan_asked++;
    }
}

/* SHIFT + HOLD ("PAUSE" on the panel): the loop stops where it is, its notes go off; again, and it
   goes on from there: every track's beat 1 moves by the time it stood. */
static void pause_toggle(int32_t now)
{
    if (!V->paused) {
        if (!V->looping)
            return;
        while (V->offs_n) {
            int pad = V->offs[V->offs_n - 1].pad, note = V->offs[V->offs_n - 1].note;
            off_remove(V->offs_n - 1);
            vamp_send(0, pad, note, 0);
        }
        V->paused_at = now;
        V->paused = 1;
        return;
    }
    int32_t d = now - V->paused_at;
    for (int k = 0; k < TRACKS; k++)
        V->tracks[k].t0 += d;
    V->anchor += d;
    V->along = LONG_AGO;                /* nobody to wait for */
    V->paused = 0;
}

void vamp_tick_engine(int32_t now)
{
    for (int i = V->offs_n - 1; i >= 0; i--)
        if (V->offs[i].t <= now) {
            int pad = V->offs[i].pad, note = V->offs[i].note;
            off_remove(i);
            vamp_send(0, pad, note, 0);
        }
    while (V->pause_done != V->pause_asked) {
        V->pause_done++;
        pause_toggle(now);
    }
    if (V->paused && !V->looping)       /* cleared while paused */
        V->paused = 0;
    if (V->paused)
        now = V->paused_at;             /* edits, x2, undo: at the stopped position */
    if (V->cmd_clear)
        clear(now);
    if (V->forget_done != V->forget_asked) {
        V->forget_done = V->forget_asked;
        forget();
        V->take_open = 0;
    }
    while (V->rest_done != V->rest_asked) {    /* SUB PAD in RESTS: a note nobody hears */
        V->rest_done++;
        if (vamp_listening() && V->once == MODE_RESTS) {
            int32_t t = V->rest_t;
            vamp_note(t, 1, PAD_REST, PLAIN, 1);
            vamp_note(t + TK(0.05f), 0, PAD_REST, PLAIN, 0);
        }
    }
    if (V->del_done != V->del_asked) {
        V->del_done = V->del_asked;
        vamp_delete_key(V->del_pad, V->del_note);
    }
    if (V->want_track != V->track)
        select_track(V->want_track);
    settings();
    while (V->rec_done != V->rec_asked) {
        V->rec_done++;
        V->recording = !V->recording;
        V->take_open = 0;
        if (!vamp_listening())
            V->along = LONG_AGO;        /* don't wait for someone who solos */
        else
            forget();                   /* off: practice, nothing is heard; on: from here on */
    }
    while (V->double_done != V->double_asked) {
        V->double_done++;
        vamp_double(now);
    }
    if (V->edit_done != V->edit_asked) {
        V->edit_done = V->edit_asked;
        vamp_edit(V->edit_op, V->edit_cell, V->edit_dir, now);
    }
    while (V->undo_done != V->undo_asked) {
        V->undo_done++;
        vamp_undo(now);
    }
    int listening = vamp_listening();
    if (listening && V->found_ready && V->once)
        V->found_ready = 0;
    if (listening && V->found_ready) {
        uint32_t newer = V->heard_count - V->found.heard;
        int from = V->heard_n - (int)newer;
        take_over(&V->found, now, LONG_AGO, TK(0.02f));
        V->found_ready = 0;
        V->take_open = 1;               /* these belong to the take-over: one undo for both */
        V->take_cycle = TAKE_ANY;
        if (from >= 0)                  /* played while the recognizer was busy */
            for (int i = from; i < V->heard_n; i++)
                over_loop(V->heard[i].t, V->heard[i].pad, V->heard[i].note, V->heard[i].vel);
        V->take_open = 0;
    }
    if (listening && V->once)
        wait_for_end(now);
    if (!listening && V->bare && V->plan_for == V->plan_asked && V->plan.beats
            && absi(V->plan.length - T->length) > T->beats)     /* the hint changed (T: rounded to beats) */
        start_once(bar_start(T, vamp_pass(now + TK(0.15f))), now, TK(0.02f));
    if (V->looping && !V->paused)
        play(now);
}
