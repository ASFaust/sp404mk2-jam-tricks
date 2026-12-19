#!/usr/bin/env python3
"""True previews of Vamp's page on the PC: compiles app1/payload/vamp.c with the loop's C code for
the host (32 bit, so that Roland's addresses fit in its import words; needs gcc-multilib), stubs
Roland's functions, plays scenes to it, logs what its draw() draws and renders that with the SP's own
fonts (app1/tools/spfont.py, needs the firmware and Pillow).

    python3 app1/proto/vamp/preview.py out.png

A scene is a list of commands for the C side, one per line:
    t SECONDS           move the clock there, ticking the engine (and the panel task) on the way
    on PAD NOTE VEL     a note played (NOTE 255: an ordinary pad); off PAD NOTE its release
    key CODE / up CODE  a button on Vamp's page; shift 0/1 holds SHIFT; knob K VALUE turns CTRL K
    draw NAME           a picture of the page now
"""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "tools"))
PAYLOAD = os.path.join(HERE, "..", "..", "payload")

HOST = r"""
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include "page.h"
#include "ram.h"
#include "vamp_state.h"

struct vamp vamp_state;
volatile uint32_t vamp_on = 1, vamp_ready = 1;
extern const struct cpage vamp_page;
void vamp_panel_tick(void);

static int shift, del, color = 1;
static int32_t popup_state[4] = {0, 0, -1, 0};      /* Roland's pop-up: +8 ms left, -1 none */
static uint32_t zero_word;                          /* the BUS FX display item: none */
static uint16_t current_page = 93, redraw_flags;
static uint32_t sys_ms, efx[16], pick[4];

static int key_is_held(int k) { return (k == KEY_SHIFT && shift) || (k == KEY_DEL && del); }
static void nop(void) {}
static int zero(void) { return 0; }
static int get_page(void) { return 93; }
static void popup(const char *s, uint32_t ms) { (void)ms; printf("popup %s\n", s); }
static void note_play(int type, int pad, int vel, int note) { (void)type; (void)pad; (void)vel; (void)note; }
static int smpl(void *t, int e) { (void)t; (void)e; return 0; }

#define IMP_DEF(name, value) const uint32_t imp_##name = (uint32_t)(value);
IMP_DEF(UI_RequestPage, nop) IMP_DEF(UI_GetCurrentPage, get_page) IMP_DEF(Key_IsHeld, key_is_held)
IMP_DEF(Page_HandlePad, zero) IMP_DEF(TopScreen_HandleKey, zero) IMP_DEF(TopScreen_KeyDown, zero)
IMP_DEF(TopScreen_KeyUp, zero) IMP_DEF(g_popup, popup_state) IMP_DEF(g_busfx_item, &zero_word) IMP_DEF(Param_Get, zero) IMP_DEF(Param_Set, zero) IMP_DEF(PickStore_Set, zero)
IMP_DEF(g_param_store, &redraw_flags) IMP_DEF(PickStore_Get, zero)
IMP_DEF(g_pick_store, pick) IMP_DEF(Page_HasEfxEdit, zero) IMP_DEF(EfxEdit_OpenOn, nop)
IMP_DEF(Knob_ToEffect, zero) IMP_DEF(Efx_Get, zero) IMP_DEF(g_efx, efx) IMP_DEF(g_efx_mfx_shown, efx)
IMP_DEF(g_current_page, &current_page) IMP_DEF(g_redraw_flags, &redraw_flags) IMP_DEF(Popup_Show, popup)
IMP_DEF(SmplTask_OnEvent, smpl) IMP_DEF(Task_SetBits, zero) IMP_DEF(g_smpl_task, pick)
IMP_DEF(Note_Play, note_play) IMP_DEF(ChromMode_ForPad, zero) IMP_DEF(g_sys_time_ms, &sys_ms)
void chrom_bend_push(int cents) { (void)cents; }
static int lights[2][5];                    /* BANK A..E: mode, level (Key_Light) */
static void key_light(int key, int mode, int level) { lights[0][key - 0x25] = mode; lights[1][key - 0x25] = level; }
IMP_DEF(PadStore_Get, zero) IMP_DEF(g_pad_store, pick) IMP_DEF(Ctx_Begin, nop) IMP_DEF(Ctx_End, nop) IMP_DEF(Key_Light, key_light)
void vamp_chrom_title(void *page, int from_tick);

void cpage_redraw(void) {}
void cpage_user_activity(void) {}
void cpage_open(const struct cpage *p) { (void)p; }
void cpage_close(void) {}
const struct cpage *cpage_current(void) { return &vamp_page; }
const struct cpage *cpage_requested(void) { return &vamp_page; }
int chrom_voices_key(void *page, int key) { return 0; }
void chrom_offset_step(int dir) { }
int chrom_scale_next(void) { return 0; }
int chrom_root_step(int dir) { return 0; }
int chrom_root_now(void) { return 0; }
int chrom_scale_now(void) { return 0; }
void chrom_refresh(void) { }
int chrom_offset_now(void) { return 0; }
void *cpage_object(void) { return pick; }
void gfx_color(cpage_ctx *c, uint32_t rgb) { (void)c; color = rgb != 0; }
void gfx_font(cpage_ctx *c, int f) { (void)c; printf("font %d\n", f); }
void gfx_fill(cpage_ctx *c, int a, int b, int x, int y) { (void)c; printf("fill %d %d %d %d %d\n", a, b, x, y, color); }
void gfx_frame(cpage_ctx *c, int a, int b, int x, int y) { (void)c; printf("frame %d %d %d %d %d\n", a, b, x, y, color); }
void gfx_line(cpage_ctx *c, int a, int b, int x, int y) { (void)c; printf("line %d %d %d %d %d\n", a, b, x, y, color); }
void gfx_clear(cpage_ctx *c) { (void)c; color = 1; printf("clear\n"); }
int gfx_text(cpage_ctx *c, int x, int y, const char *s) { (void)c; printf("text L %d %d %d %s\n", x, y, color, s); return x; }
void gfx_text_centred(cpage_ctx *c, int x, int y, const char *s) { (void)c; printf("text C %d %d %d %s\n", x, y, color, s); }
void gfx_text_right(cpage_ctx *c, int x, int y, const char *s) { (void)c; printf("text R %d %d %d %s\n", x, y, color, s); }

int main(void)
{
    /* vamp.c's own words live at a fixed address (ram.h) */
    if (mmap((void *)(PAYLOAD_RAM_START & ~0xFFFu), 0x2000, PROT_READ | PROT_WRITE,
             MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED, -1, 0) == MAP_FAILED)
        return 2;
    vamp_defaults();
    vamp_reset(0);
    vamp_undo_clear();
    char line[256], a[64];
    int32_t now = 0;
    while (fgets(line, sizeof line, stdin)) {
        double t;
        int p, q, v;
        if (sscanf(line, "t %lf", &t) == 1) {
            int32_t to = (int32_t)(t * TK_PER_S);
            while (now < to) {
                now += 64;                          /* 2.67 ms, as SMPL_TASK is woken */
                if (now > to)
                    now = to;
                V->clock = now;
                sys_ms = (uint32_t)(now / 24);
                vamp_tick_engine(now);
                if (now % 240 < 64)                 /* the panel task, every 10 ms */
                    vamp_panel_tick();
                if (now % 720 < 64)                 /* the page's tick, 30 ms */
                    vamp_page.tick(30);
            }
        } else if (sscanf(line, "on %d %d %d", &p, &q, &v) == 3) {
            vamp_note(now, 1, p, q, v);
        } else if (sscanf(line, "off %d %d", &p, &q) == 2) {
            vamp_note(now, 0, p, q, 0);
        } else if (sscanf(line, "key %d", &p) == 1) {
            del |= p == KEY_DEL;                    /* held until its "up" */
            vamp_page.key_down(p);
        } else if (sscanf(line, "up %d", &p) == 1) {
            del &= p != KEY_DEL;
            vamp_page.key_up(p);
        } else if (sscanf(line, "shift %d", &p) == 1) {
            shift = p;
        } else if (sscanf(line, "knob %d %d", &p, &q) == 2) {
            sys_ms += 1000;                         /* past the pot jitter guard */
            vamp_page.knob(p, q);
        } else if (sscanf(line, "chrom %63s", a) == 1) {
            /* Roland's chromatic page (its pad cells, from its constructor's tables), then our title */
            void *page[16] = {0};
            page[0x34 / 4] = pick;
            printf("frame-start %s\n", a);
            color = 1;
            printf("clear\n");
            gfx_font(0, 15);
            gfx_text_centred(0, 64, 2, "CHROMATIC MODE");
            gfx_font(0, 29);
            gfx_text(0, 91, 20, "BANK PAD");
            for (int i = 0; i < 16; i++)
                gfx_frame(0, 8 + 19 * (i % 4), 18 + 11 * (i / 4), 27 + 19 * (i % 4), 29 + 11 * (i / 4));
            uint16_t was = current_page;
            current_page = 0x18;
            vamp_chrom_title(page, 0);
            current_page = was;
            printf("frame-end\n");
        } else if (sscanf(line, "draw %63s", a) == 1) {
            printf("frame-start %s\n", a);
            color = 1;
            vamp_page.draw(0);
            printf("frame-end\n");
        }
        fflush(stdout);
    }
    return 0;
}
"""

SOURCES = ["vamp.c", "vamp_engine.c", "vamp_find.c", "vamp_undo.c"]


def build(tmp):
    host = os.path.join(tmp, "host.c")
    with open(host, "w") as f:
        f.write(HOST)
    exe = os.path.join(tmp, "vamp_preview")
    subprocess.run(["gcc", "-m32", "-O1", "-g", "-w", "-DVAMP_HOST", "-I", PAYLOAD, host,
                    *[os.path.join(PAYLOAD, s) for s in SOURCES], "-lm", "-o", exe], check=True)
    return exe


def frames(exe, script):
    out = subprocess.run([exe], input=script, capture_output=True, text=True, check=True).stdout
    shots, ops, name, popups = [], None, None, []
    for line in out.splitlines():
        if line.startswith("frame-start "):
            name, ops = line[12:], []
        elif line == "frame-end":
            shots.append((name, ops, popups[-1] if popups else None))
            popups = []
        elif line.startswith("popup "):
            popups.append(line[6:])
        elif ops is not None:
            ops.append(line)
    return shots


def render(ops):
    import spfont
    from PIL import Image
    img = Image.new("1", (128, 64), 0)
    font = 14

    def put(x, y, c):
        if 0 <= x < 128 and 0 <= y < 64:
            img.putpixel((x, y), c)

    def width(text):
        return sum(spfont.glyph(font, ch)[0] for ch in text)

    for op in ops:
        w = op.split(" ")
        if w[0] == "font":
            font = int(w[1])
        elif w[0] == "clear":
            img.paste(0, (0, 0, 128, 64))
        elif w[0] in ("fill", "frame", "line"):
            x0, y0, x1, y1, c = map(int, w[1:6])
            for y in range(min(y0, y1), max(y0, y1) + 1):
                for x in range(min(x0, x1), max(x0, x1) + 1):
                    if w[0] == "fill" or x in (x0, x1) or y in (y0, y1):
                        put(x, y, c)
        elif w[0] == "text":
            align, x, y, c, text = w[1], int(w[2]), int(w[3]), int(w[4]), " ".join(w[5:])
            if align == "C":
                x -= width(text) // 2
            elif align == "R":
                x -= width(text)
            spfont.draw(lambda a, b: put(a, b, c), font, x, y, text)
    return img


def sheet(shots, path, scale=3):
    from PIL import Image, ImageDraw
    cols = 3
    cw, ch = 128 * scale + 16, 64 * scale + 40
    rows = (len(shots) + cols - 1) // cols
    out = Image.new("RGB", (cols * cw, rows * ch), (40, 40, 40))
    d = ImageDraw.Draw(out)
    for i, (name, ops, popup) in enumerate(shots):
        x, y = i % cols * cw + 8, i // cols * ch + 8
        lcd = render(ops).convert("L").resize((128 * scale, 64 * scale), Image.NEAREST)
        out.paste(Image.merge("RGB", [lcd.point(lambda v: 60 + v * 140 // 255)] * 2
                              + [lcd.point(lambda v: 90 + v * 165 // 255)]), (x, y))
        d.text((x, y + 64 * scale + 6), name.replace("_", " ") + (f"   [pop-up: {popup}]" if popup else ""),
               fill=(230, 230, 230))
    out.save(path)


def riff(t0, notes, step):
    lines = []
    for i, q in enumerate(notes):
        lines += [f"t {t0 + i * step:.4f}", f"on 5 {q} 100", f"t {t0 + i * step + step / 2:.4f}", f"off 5 {q}"]
    return lines


def scenes():
    """The screens of the sequence edit mode, the knobs and the tracks"""
    step, n = 0.25, 8
    a = [48, 51, 55, 51, 53, 51, 55, 58]
    s = ["t 0.5", "draw listening", "key 64", "key 64", "t 0.55", "draw wheel:_RESTS", "key 63", "key 63"]
    s += ["t 0.6", "on 5 48 100", "t 0.65", "off 5 48", "key 26", "t 0.7", "up 26", "t 0.75",
          "draw DEL_alone:_listener_reset"]
    s += riff(1, a, step) + riff(1 + n * step, a, step)
    length = n * step
    t = 1 + 3 * length
    s += [f"t {t:.3f}", "draw a_loop", "chrom chromatic:_1_part"]
    s += ["key 35", f"t {t + 0.5 * length:.3f}"]                      # COPY: x2
    s += riff(1 + 4 * length + 0.5 * step, [60, 62, 63, 62], 2 * step)  # a part B over the second half
    t = 1 + 6 * length
    s += [f"t {t:.3f}", "draw two_parts"]
    s += ["key 35", f"t {t + 0.3:.3f}", "draw x2_again", "chrom chromatic:_x4"]
    s += ["key 64", "t %.3f" % (t + 0.35), "draw wheel:_select"]
    s += ["key 64", "t %.3f" % (t + 0.4), "draw wheel:_next_part"]
    s += ["key 49", "t %.3f" % (t + 0.45), "draw press:_menu"]
    s += ["key 64", "key 64", "t %.3f" % (t + 0.5), "draw menu:_DUPLICATE"]
    s += ["key 49", "t %.3f" % (t + 0.55), "draw duplicated"]
    s += ["key 49", "key 64", "key 64", "key 64", "key 49", "t %.3f" % (t + 0.6), "draw REVERSE"]
    s += ["key 49", "key 49", "t %.3f" % (t + 0.65), "draw MOVE"]
    s += ["key 63", "t %.3f" % (t + 0.7), "draw moved_left"]
    s += ["key 34", "key 34", "t %.3f" % (t + 0.75), "draw EXIT_twice"]
    s += ["key 64", "key 49"] + ["key 64"] * 4 + ["t %.3f" % (t + 0.76), "draw menu:_LENGTH"]
    s += ["key 49", "key 63", "t %.3f" % (t + 0.77), "draw LENGTH:_one_beat_less"]
    s += ["key 49", "t %.3f" % (t + 0.775), "draw a_shorter_bar"]
    s += ["key 49"] + ["key 64"] * 5 + ["t %.3f" % (t + 0.78), "draw menu:_PHASE"]
    s += ["key 49", "key 64", "t %.3f" % (t + 0.785), "draw PHASE:_a_step_later"]
    s += ["key 49", "key 34", "t %.3f" % (t + 0.79), "draw after_PHASE", "chrom chromatic:_after_edits"]
    s += ["knob 1 70", "knob 2 80", "t %.3f" % (t + 0.8), "draw SWING,_REC_CHORD",
          "shift 1", "knob 1 80", "t %.3f" % (t + 0.82), "draw SHIFT:_GRID_16", "shift 0"]
    s += ["shift 0", "shift 1", "key 20", "shift 0", "t %.3f" % (t + 0.85), "draw undo"]
    s += ["shift 1", "key 38", "shift 0", "t %.3f" % (t + 0.9), "draw SHIFT_+_BANK_B"]
    s += ["t %.3f" % (t + 1.0), "draw B_listens"]
    b = [67, 70, 72, 70, 74, 79]
    s += riff(t + 1.0, b, 0.25) + riff(t + 2.5, b, 0.25)     # 3/4 over 4/4, twice
    s += ["t %.3f" % (t + 4.6), "draw track_B_in_3/4", "chrom chromatic:_B"]
    s += ["shift 1", "key 38", "shift 0", "t %.3f" % (t + 4.7), "draw again:_B_muted"]
    return "\n".join(s) + "\n"


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "vamp_preview.png"
    with tempfile.TemporaryDirectory() as tmp:
        shots = frames(build(tmp), scenes())
    sheet(shots, path)
    print(f"wrote {path} ({len(shots)} screens)")


if __name__ == "__main__":
    main()
