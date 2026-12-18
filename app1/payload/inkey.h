#ifndef INKEY_H
#define INKEY_H

#include <stdint.h>

/* The 16 table values Roland's code should see for this scale, root and offset
   (scale: 0 Chrom, 1 Maj, 2 Min, 3 Dorian, 4 Phryd., 5 Penta M, 6 Penta m). */
void inkey_fill(int32_t out[16], int32_t scale, int32_t root, int32_t offset);

/* The highest offset (param 0xC0) for this scale: Roland's +4 for Chrom; a whole octave of scale
   steps for the others, so the bottom-left pad reaches the root two octaves down (root - 24,
   the lowest note Roland's scale check passes). */
int32_t inkey_offset_max(int32_t scale);

/* Param_GetRange's 0xC0 case (hooks.S range_chrom_offset): the maximum, for the current scale. */
int32_t chrom_offset_max(void);

/* Rewrites Roland's five pad tables from the current scale, root and offset. */
void inkey_update(void);

#endif
