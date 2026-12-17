/* Two bank buttons pressed together on the top screen open one of our pages:
 * A + B the tuner (patch "tuner"), B + C Vamp (patch "vamp"). Like Roland's D + E for DJ mode
 * (TopScreen_HandleKey, cases 0x28/0x29): the first bank key has already switched the bank by the
 * time the second arrives, so every press saves the bank and the pair puts it back.
 */
#include <stdint.h>

#include "imports.h"
#include "page.h"
#include "ram.h"

/* Set to 1 in the image by the patches "tuner" and "vamp" (make_image.py) */
const volatile uint8_t combo_tuner = 0;
const volatile uint8_t combo_vamp = 0;

extern const struct cpage tuner_page, vamp_page;
void vamp_enter(void);

#define TopScreen_KeyDown ((int (*)(void *, int))IMP(TopScreen_KeyDown))  /* top screen vtable slot 0x18 */
#define UI_GetCurrentPage ((int (*)(void))IMP(UI_GetCurrentPage))
#define Key_IsHeld ((int (*)(int))IMP(Key_IsHeld))
#define PadStore_Get ((int (*)(void *, int, int))IMP(PadStore_Get))
#define PadStore_Set ((void (*)(void *, int, int, int))IMP(PadStore_Set))
#define PAD_STORE ((void *)IMP(g_pad_store))    /* value 0 = current bank 0..9 */
#define BANK_KEY_LAST (*(volatile uint8_t *)IMP(g_bank_key_last))
#define BANK_KEY_INDEX (*(volatile uint8_t *)IMP(g_bank_key_index))
#define BANK_F_TO_J ((volatile uint8_t *)IMP(g_bank_f_to_j))  /* per bank key A..E: showing F..J */
#define PAGE_TOP 1

#define SAVED_BANK (*(volatile uint32_t *)COMBO_RAM)

static void restore_bank(int bank)      /* as TopScreen_HandleKey before DJ mode */
{
    if (bank < 0 || bank > 9)
        return;
    PadStore_Set(PAD_STORE, 0, bank, 0);
    BANK_KEY_LAST = (uint8_t)(KEY_BANK_A + bank % 5);
    for (int i = 0; i < 5; i++)
        BANK_F_TO_J[i] = 0;
    BANK_KEY_INDEX = 0;
    if (bank > 4)
        BANK_F_TO_J[bank % 5] = 1;
}

static const struct cpage *pair(int key, int other)
{
    if (!Key_IsHeld(other))
        return 0;
    if (key + other == KEY_BANK_A + KEY_BANK_B)
        return combo_tuner ? &tuner_page : 0;
    return combo_vamp ? &vamp_page : 0;
}

/* Top screen vtable slot 0x18 (key down), word 0x8022CE74. */
int hook_top_key_down(void *page, int key)
{
    if (key >= KEY_BANK_A && key <= KEY_BANK_C && UI_GetCurrentPage() == PAGE_TOP) {
        const struct cpage *open = key == KEY_BANK_B ? 0 : pair(key, KEY_BANK_B);
        if (key == KEY_BANK_B && !(open = pair(key, KEY_BANK_A)))
            open = pair(key, KEY_BANK_C);
        if (open) {
            restore_bank((int)SAVED_BANK);
            if (open == &vamp_page)
                vamp_enter();
            cpage_open(open);
            return 1;
        }
        SAVED_BANK = (uint32_t)PadStore_Get(PAD_STORE, 0, 0);
    }
    return TopScreen_KeyDown(page, key);
}
