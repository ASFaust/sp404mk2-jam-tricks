/* The splice-decision cache: see tcache.h. */

#include "tcache.h"

typedef struct {
    TcKey key;
    uint32_t used;                      /* tick of the last tcache_get that returned it; 0 = empty */
    uint32_t _pad;
    TsxList list;                       /* then its records, up to the slot's end */
} TcSlot;

#define TC_RECORDS ((TC_SLOT - sizeof(TcSlot)) / sizeof(TsxSplice))

typedef struct {                        /* at the start of the arena; the slots follow from TC_SLOT on */
    uint32_t magic;                     /* TC_MAGIC once set up (the RAM is garbage at power-on) */
    uint32_t slots;
    uint32_t tick;
} TcArena;

#define TC_MAGIC 0x54434831u            /* "TCH1" */

/* A fixed address on the device (the payload has no writable globals); on the PC a buffer the test
   hands in. */
#ifdef TSX_HOST
uint8_t *tcache_host_arena;
#define ARENA ((TcArena *)tcache_host_arena)
#else
#include "ram.h"
#define ARENA ((TcArena *)AUDIO_RAM)
#endif
#define SLOT(a, i) ((TcSlot *)((uint8_t *)(a) + TC_SLOT * (1 + (i))))

uint32_t tcache_hash(const void *p, uint32_t n, uint32_t h)
{
    const uint8_t *b = p;
    for (uint32_t i = 0; i < n; i++)
        h = (h ^ b[i]) * 16777619u;
    return h;
}

void tcache_init(uint32_t bytes)
{
    TcArena *a = ARENA;
    a->slots = bytes / TC_SLOT - 1;     /* the first slot's room holds the header */
    a->tick = 0;
    for (uint32_t i = 0; i < a->slots; i++)
        SLOT(a, i)->used = 0;
    a->magic = TC_MAGIC;
}

int tcache_ready(void)
{
    return ARENA->magic == TC_MAGIC;
}

static int same(const TcKey *a, const TcKey *b)
{
    return a->pad == b->pad && a->rate_q14 == b->rate_q14 && a->ratio_bits == b->ratio_bits
        && a->nch == b->nch && a->record_hash == b->record_hash && a->head_hash == b->head_hash;
}

TsxList *tcache_get(const TcKey *k, int (*in_use)(const TsxList *))
{
    TcArena *a = ARENA;
    if (a->magic != TC_MAGIC || !a->slots)
        return 0;
    if (++a->tick == 0) {               /* after 4 billion notes: the ages start again */
        for (uint32_t i = 0; i < a->slots; i++)
            if (SLOT(a, i)->used)
                SLOT(a, i)->used = 1;
        a->tick = 2;
    }
    TcSlot *victim = 0;
    for (uint32_t i = 0; i < a->slots; i++) {
        TcSlot *t = SLOT(a, i);
        if (t->used && same(&t->key, k)) {
            t->used = a->tick;
            return &t->list;
        }
        if ((!victim || t->used < victim->used) && !(t->used && in_use && in_use(&t->list)))
            victim = t;
    }
    if (!victim)
        return 0;
    victim->key = *k;
    victim->used = a->tick;
    TsxList *l = &victim->list;
    l->n = 0;
    l->cap = (int32_t)TC_RECORDS;
    l->end_at = 0;
    l->full = 0;
    return l;
}
