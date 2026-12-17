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
    int32_t cells, n, length, beats, parts, t0, first, usual, tol;
    uint8_t bare, unused[3];
    uint8_t letters[MAX_CELLS];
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
    uint32_t notes = (uint32_t)V->n * sizeof(struct vnote);
    h.size = sizeof h + notes + 4;
    h.cells = V->cells;
    h.n = V->n;
    h.length = V->length;
    h.beats = V->beats;
    h.parts = V->parts;
    h.t0 = V->t0;
    h.first = V->first;
    h.usual = V->usual;
    h.tol = V->tol;
    h.bare = V->bare;
    h.unused[0] = h.unused[1] = h.unused[2] = 0;
    for (int i = 0; i < MAX_CELLS; i++)
        h.letters[i] = V->letters[i];
    while (V->undo_n && V->undo_used + h.size > UNDO_BYTES)
        drop_oldest();
    uint32_t at = (V->undo_head + V->undo_used) % UNDO_BYTES;
    ring_put(at, &h, sizeof h);
    ring_put(at + sizeof h, V->notes, notes);
    ring_put(at + sizeof h + notes, &h.size, 4);
    V->undo_used += h.size;
    V->undo_n++;
    V->take_open = 0;
}

/* The notes played into the loop: one snapshot for each cycle of the whole loop that gets some */
void vamp_undo_take(int32_t t)
{
    int32_t cycle = vamp_pass(t) - V->first;
    cycle = cycle >= 0 ? cycle / V->cells : -((-cycle + V->cells - 1) / V->cells);
    if (V->take_open && (V->take_cycle == cycle || V->take_cycle == TAKE_ANY))
        return;
    vamp_undo_save();
    V->take_open = 1;
    V->take_cycle = cycle;
}

/* Back to the newest snapshot. 0: there is none. */
int vamp_undo(int32_t now)
{
    if (!V->undo_n)
        return 0;
    uint32_t end = (V->undo_head + V->undo_used) % UNDO_BYTES;
    uint32_t size = ring_word(end + UNDO_BYTES - 4);
    uint32_t at = (end + UNDO_BYTES - size) % UNDO_BYTES;
    struct vsnap h;
    ring_get(at, &h, sizeof h);
    V->undo_used -= size;
    V->undo_n--;
    V->take_open = 0;
    V->held_n = 0;                      /* they point at notes that may be gone */
    if (!h.cells) {                     /* before the take-over: listen afresh */
        V->cells = V->n = 0;
        V->heard_n = 0;
        V->heard_count++;
        V->looked_at = V->heard_count;
        V->found_ready = 0;
        V->plan.beats = 0;
        V->plan_asked++;
        V->bare = 0;
        V->full = 0;
        return 1;
    }
    ring_get(at + sizeof h, V->notes, (uint32_t)h.n * sizeof(struct vnote));
    V->n = h.n;
    V->length = h.length;
    V->beats = h.beats;
    V->parts = h.parts;
    V->t0 = h.t0;
    V->first = h.first;
    V->usual = h.usual;
    V->tol = h.tol;
    V->bare = h.bare;
    for (int i = 0; i < MAX_CELLS; i++)
        V->letters[i] = h.letters[i];
    V->full = 0;
    V->lead = 0;
    V->along = LONG_AGO;
    V->cells = h.cells;
    /* the snapshot's pass marks are old: due ones count as played, the rest still comes */
    int c = vamp_pass(now);
    for (int i = 0; i < V->n; i++) {
        struct vnote *x = &V->notes[i];
        x->pos = vamp_snap(x->raw, x->finer);   /* QUANT or SWING may have changed since */
        x->done = V->t0 + c * V->length + x->pos < now ? c : c - 1;
        x->by = LONG_AGO;
    }
    return 1;
}
