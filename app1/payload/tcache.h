#ifndef TCACHE_H
#define TCACHE_H

/* The splice-decision cache (docs/app1/topics/time-stretch.md, "Splice-decision cache"): one splice
   list (tsx.h TsxList) per note, kept in fixed slots, the least recently used one replaced. Runs in
   SMPL_TASK only, like tsx_run. */

#include <stdint.h>
#include "tsx.h"

typedef struct {                        /* what makes two notes splice alike */
    int32_t pad;                        /* 0..159 */
    uint32_t rate_q14;                  /* pitch */
    uint32_t ratio_bits;                /* time ratio (float bits) */
    uint32_t nch;
    uint32_t record_hash;               /* the pad's 0xAC-byte record: sample, START, END, LOOP, mode */
    uint32_t head_hash;                 /* the first source samples in the ring: the audio itself */
} TcKey;

#define TC_SLOT 0x2000                  /* bytes per note: header + list, ~500 splices */

/* Set up the arena (AUDIO_RAM on the device; on the PC `tcache_host_arena`), `bytes` long. Its
   magic survives a warm restart, which is harmless: an old list only matches a note that is still
   alike in every part of the key. */
void tcache_init(uint32_t bytes);
int tcache_ready(void);                 /* 1 once set up */

/* The note's list: one to replay (it holds splices or an end_at), or a fresh empty one that the
   voice records into, or NULL (off, or every slot held by a playing voice). `in_use(list)` says
   whether a voice still holds a list; such a slot is never replaced. */
TsxList *tcache_get(const TcKey *k, int (*in_use)(const TsxList *));

/* FNV-1a; start with TC_SEED (not FNV's own basis 0x811C9DC5: the build would take it for a
   Roland address) */
#define TC_SEED 0x6A09E667u
uint32_t tcache_hash(const void *p, uint32_t n, uint32_t h);

#endif
