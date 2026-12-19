/* Vamp's undo (SHIFT + PATTERN SELECT): a journal of snapshots of the loop, each taken just before
 * an edit, the newest popped by undo. Edits: the take-over (undo goes back to listening), x2, DEL
 * of a loop, and the notes played into it, one snapshot per cycle of the whole loop in which
 * something was played (like the layers of a looper). Not edits: the quantize strength (the raw
 * timing is kept), the METER hint correcting a loop that is still the riff played ONCE, REC.
 *
 * The journal is a ring of bytes: an entry is its size, the loop's header, its notes, and the
 * size again, so it can be walked from either end. When it is full, the oldest entries go.
 * SMPL_TASK only, like the rest of the engine; the panel task just counts presses (undo_asked).
 */
#include "vamp_state.h"

#define LONG_AGO (-0x40000000)

struct vsnap {
    uint32_t size;                      /* of the whole entry, trailer included */
    int32_t bars, n, length, beats, per_beat, t0, first, usual, tol;
    uint8_t bare, track, joined, unused;      /* joined: undo the entry before it too (SHIFT + DEL) */
    uint8_t letters[MAX_BARS];
    uint8_t lbeats[MAX_BARS];
};

static void ring_put(uint32_t at, const void *src, uint32_t len)
{
    const uint8_t *s = src;
    for (uint32_t i = 0; i < len; i++)
        V->undo_buf[(at + i) % UNDO_BYTES] = s[i];
}

static void ring_get(uint32_t at, void *dst, uint32_t len)
{
    uint8_t *d = dst;
    for (uint32_t i = 0; i < len; i++)
        d[i] = V->undo_buf[(at + i) % UNDO_BYTES];
}

static uint32_t ring_word(uint32_t at)
{
    uint32_t w;
    ring_get(at % UNDO_BYTES, &w, 4);
    return w;
}

void vamp_undo_clear(void)
{
    V->undo_head = V->undo_used = V->undo_n = 0;
    V->take_open = 0;
}

static void drop_oldest(void)
{
    uint32_t size = ring_word(V->undo_head);
    V->undo_head = (V->undo_head + size) % UNDO_BYTES;
    V->undo_used -= size;
    V->undo_n--;
}

void vamp_undo_save(void)
{
    struct vsnap h;
    uint32_t notes = (uint32_t)T->n * sizeof(struct vnote);
    h.size = sizeof h + notes + 4;
    h.bars = T->bars;
    h.n = T->n;
    h.length = T->length;
    h.beats = T->beats;
    h.per_beat = T->per_beat;
    h.t0 = T->t0;
    h.first = T->first;
    h.usual = T->usual;
    h.tol = T->tol;
    h.bare = V->bare;
    h.track = V->track;
    h.joined = h.unused = 0;
    for (int i = 0; i < MAX_BARS; i++)
        h.letters[i] = T->letters[i], h.lbeats[i] = T->lbeats[i];
    while (V->undo_n && V->undo_used + h.size > UNDO_BYTES)
        drop_oldest();
    uint32_t at = (V->undo_head + V->undo_used) % UNDO_BYTES;
    ring_put(at, &h, sizeof h);
    ring_put(at + sizeof h, T->notes, notes);
    ring_put(at + sizeof h + notes, &h.size, 4);
    V->undo_used += h.size;
    V->undo_n++;
    V->take_open = 0;
}

/* The notes played into the loop: one snapshot for each cycle of the whole loop that gets some */
void vamp_undo_take(int32_t t)
{
    int32_t cycle = vamp_pass(t) - T->first;
    cycle = cycle >= 0 ? cycle / T->bars : -((-cycle + T->bars - 1) / T->bars);
    if (V->take_open && (V->take_cycle == cycle || V->take_cycle == TAKE_ANY))
        return;
    vamp_undo_save();
    V->take_open = 1;
    V->take_cycle = cycle;
}

static uint32_t newest(void)
{
    uint32_t end = (V->undo_head + V->undo_used) % UNDO_BYTES;
    return (end + UNDO_BYTES - ring_word(end + UNDO_BYTES - 4)) % UNDO_BYTES;
}

/* The newest entry and the one before it are one step of undo */
void vamp_undo_join(void)
{
    if (V->undo_n < 2)
        return;
    uint8_t one = 1;
    ring_put(newest() + __builtin_offsetof(struct vsnap, joined), &one, 1);
}

static int undo_one(int32_t now, int *joined)
{
    if (!V->undo_n)
        return 0;
    uint32_t at = newest();
    struct vsnap h;
    ring_get(at, &h, sizeof h);
    *joined = h.joined;
    V->undo_used -= h.size;
    V->undo_n--;
    V->take_open = 0;
    V->held_n = 0;                      /* they point at notes that may be gone */
    if (!h.bars) {                     /* before the take-over: listen afresh */
        for (int k = 0; k < TRACKS; k++)
            V->tracks[k].bars = V->tracks[k].n = 0;
        V->looping = 0;
        V->track = V->want_track = h.track;
        V->heard_n = 0;
        V->heard_count++;
        V->looked_at = V->heard_count;
        V->found_ready = 0;
        V->plan.beats = 0;
        V->plan_asked++;
        V->bare = 0;
        return 1;
    }
    V->track = V->want_track = h.track;         /* show what came back */
    V->heard_n = 0;                     /* what was heard since belongs to what is undone */
    V->heard_count++;
    V->looked_at = V->heard_count;
    V->found_ready = 0;
    V->plan.beats = 0;
    V->plan_for = ++V->plan_asked;
    ring_get(at + sizeof h, T->notes, (uint32_t)h.n * sizeof(struct vnote));
    T->n = h.n;
    T->length = h.length;
    T->beats = h.beats;
    T->per_beat = h.per_beat;
    T->t0 = h.t0;
    T->first = h.first;
    T->usual = h.usual;
    T->tol = h.tol;
    V->bare = h.bare;
    for (int i = 0; i < MAX_BARS; i++)
        T->letters[i] = h.letters[i], T->lbeats[i] = h.lbeats[i];
    T->full = 0;
    V->lead = 0;
    V->along = LONG_AGO;
    T->bars = h.bars;
    for (int i = 0; i < T->n; i++)      /* QUANT or SWING may have changed since */
        T->notes[i].pos = vamp_snap(T->notes[i].raw, T->notes[i].finer);
    if (!V->looping) {                  /* all was cleared: the others come back empty, or with their own undo */
        for (int k = 0; k < TRACKS; k++)
            if (k != V->track)
                vamp_track_empty(k);
        V->looping = 1;
    }
    if (T->n && !vamp_fixed_beat()) {  /* nothing else plays: its tempo is the tempo */
        V->beat = T->length / T->beats;
        V->anchor = T->t0;
    }
    vamp_resync(now);                   /* the snapshot's pass marks are old */
    return 1;
}

/* Back to the newest snapshot (and those joined with it). 0: there is none. */
int vamp_undo(int32_t now)
{
    int joined = 0, any = 0;
    do
        any |= undo_one(now, &joined);
    while (joined);
    return any;
}
