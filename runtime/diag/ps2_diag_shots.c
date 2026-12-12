/* Scripted screenshots and buffer dumps.  Everything written is game artwork.
 *
 * PS2_SHOT_EVERY=N writes out/shot_NNNNNN.ppm every N present calls, from call
 * PS2_SHOT_FROM on.  PS2_SHOT_AB=1 adds, three calls later, a second picture
 * drawn with the original textures (_orig).
 *
 * With PS2_DUMP_SWAP=1 as well, and N of 40 or more, one of these saves the
 * whole window every N drawn frames:
 *   PS2_SHOT_DEPTH=1       in colour, then 20 frames later as the depth view
 *   PS2_SHOT_AO=1          with ambient occlusion off, on, and alone
 *   PS2_SHOT_DEBAND_AB=1   with debanding as set, and off (pause the game)
 * PS2_DEPTH_LOG=1 lists the depth writes of each frame shown as depth.
 *
 * Settings are never written: the occlusion and debanding aids are overrides
 * that the renderer reads. */
#include "ps2_diag.h"
#include <stdio.h>
#include <stdlib.h>

enum { AO_OFF, AO_ON, AO_ONLY };            /* ps2_cfg.ao */

static int env_on(const char *name) { return getenv(name) != NULL; }

/* ---- overrides ---- */
static int ao_override = -1;                /* -1: none */
static int deband_off, hd_off;

int ps2_diag_ao(int configured) {
    static int env = -2;                    /* PS2_AO=0|1|2 */
    if (env == -2) {
        const char *e = getenv("PS2_AO");
        int v = e ? atoi(e) : -1;
        env = !e ? -1 : v > AO_OFF && v <= AO_ONLY ? v : AO_OFF;
    }
    return ao_override >= 0 ? ao_override : env >= 0 ? env : configured;
}

int ps2_diag_deband(int configured) { return deband_off ? 0 : configured; }
int ps2_diag_hd_off(void) { return hd_off; }

int ps2_diag_depth_view_start(void) {
    const char *e = getenv("PS2_DEPTH_VIEW");
    return e ? atoi(e) : 0;
}

/* ---- PS2_SHOT_EVERY, on the graphics thread ---- */
static long shot_every_env(void) {
    static long every = -1;
    if (every < 0) {
        const char *e = getenv("PS2_SHOT_EVERY");
        every = e ? strtol(e, NULL, 0) : 0;
        if (every < 0) every = 0;
    }
    return every;
}

void ps2_diag_shots_present(void) {
    static u64 calls, ab_of;
    static int ab = -1;
    static long long from = -1;             /* PS2_SHOT_FROM=<present> */
    const long every = shot_every_env();
    char name[64];
    if (ab < 0) ab = env_on("PS2_SHOT_AB");
    if (hd_off && calls == ab_of + 3u) {
        snprintf(name, sizeof name, "out/shot_%06llu_orig.ppm",
                 (unsigned long long)ab_of);
        ps2_vk_screenshot(name);
        hd_off = 0;
    }
    if (from < 0) {
        const char *e = getenv("PS2_SHOT_FROM");
        from = e ? atoll(e) : 0;
    }
    if (every > 0 && calls >= (u64)from && calls % (u64)every == 0) {
        if (ab) { hd_off = 1; ab_of = calls; }
        snprintf(name, sizeof name, "out/shot_%06llu.ppm",
                 (unsigned long long)calls);
        ps2_vk_screenshot(name);
    }
    calls++;
}

/* ---- window pictures, on the renderer thread ---- */
enum { WIN_NONE, WIN_DEPTH, WIN_AO, WIN_DEBAND };

static int window_kind(void) {
    static int kind = -1;
    if (kind < 0)
        kind = !ps2_diag_want_swap() || shot_every_env() < 40 ? WIN_NONE
             : env_on("PS2_SHOT_AO") ? WIN_AO
             : env_on("PS2_SHOT_DEBAND_AB") ? WIN_DEBAND
             : env_on("PS2_SHOT_DEPTH") ? WIN_DEPTH : WIN_NONE;
    return kind;
}

static int window_phase(u64 frames) {
    return (int)(frames % (u64)shot_every_env());
}

int ps2_diag_window_shot_due(u64 frames) {
    static u64 last = ~0ull;
    const int kind = window_kind();
    if (kind == WIN_NONE || frames == last) return 0;
    const int phase = window_phase(frames);
    if (kind == WIN_AO ? phase != 0 && phase != 6 && phase != 12
                       : phase != 0 && phase != 20)
        return 0;
    last = frames;
    return 1;
}

static void write_rgb(const char *path, const u8 *px, u32 stride, u32 w, u32 h) {
    FILE *f = fopen(path, "wb");
    if (!f) return;
    fprintf(f, "P6\n%u %u\n255\n", w, h);
    for (u32 y = 0; y < h; y++) {
        const u8 *row = px + (size_t)y * stride * 4;
        for (u32 x = 0; x < w; x++) {
            fputc(row[x * 4 + 0], f);
            fputc(row[x * 4 + 1], f);
            fputc(row[x * 4 + 2], f);
        }
    }
    fclose(f);
}

void ps2_diag_window_shot(u64 frames, const u8 *px, u32 w, u32 h,
                          int *depth_view_mode, int *depth_view_log) {
    const int kind = window_kind(), phase = window_phase(frames);
    const char *what = kind == WIN_AO
        ? (phase == 0 ? "colour" : phase == 6 ? "ao" : "aoonly")
        : kind == WIN_DEBAND ? (phase ? "nodeband" : "colour")
        : (phase ? "depth" : "colour");
    char path[64];
    snprintf(path, sizeof path, "shot_%06llu_%s.ppm",
             (unsigned long long)(frames - (u64)phase), what);
    write_rgb(path, px, w, w, h);
    if (kind == WIN_AO) {
        ao_override = phase == 0 ? AO_ON : phase == 6 ? AO_ONLY : AO_OFF;
    } else if (kind == WIN_DEBAND) {
        deband_off = !phase;
    } else {
        *depth_view_mode = phase ? 0 : 1;   /* off, grey */
        if (!phase && env_on("PS2_DEPTH_LOG")) *depth_view_log = 1;
    }
}

/* ---- dumps that go with a screenshot ---- */
int ps2_diag_want_swap(void) {
    static int v = -1;
    if (v < 0) v = env_on("PS2_DUMP_SWAP");
    return v;
}

int ps2_diag_want_depth(void) {
    static int v = -1;
    if (v < 0) {
        const char *e = getenv("PS2_DUMP_DEPTH");
        v = e && *e && *e != '0';
    }
    return v;
}

int ps2_diag_want_rts(void) { return env_on("PS2_DUMP_RTS"); }
int ps2_diag_no_overlay_shot(void) { return env_on("PS2_SHOT_NO_OVERLAY"); }
int ps2_diag_full_rt(void) { return env_on("PS2_FULL_RT"); }

static void write_alpha(const char *path, const u8 *px, u32 w, u32 h) {
    FILE *f = fopen(path, "wb");
    if (!f) return;
    fprintf(f, "P5\n%u %u\n255\n", w, h);
    for (u32 y = 0; y < h; y++)
        for (u32 x = 0; x < w; x++) fputc(px[((size_t)y * w + x) * 4 + 3], f);
    fclose(f);
}

static void write_depth(const char *path, const float *d, u32 w, u32 h) {
    float lo = 1e30f, hi = -1e30f;
    const u32 n = w * h;
    for (u32 k = 0; k < n; k++) { if (d[k] < lo) lo = d[k]; if (d[k] > hi) hi = d[k]; }
    ps2_log("vk: depth buffer of target 0 spans %.6f .. %.6f", (double)lo, (double)hi);
    FILE *f = fopen(path, "wb");
    if (!f) return;
    const float span = hi > lo ? hi - lo : 1.0f;
    fprintf(f, "P5\n%u %u\n255\n", w, h);
    for (u32 k = 0; k < n; k++) {
        int b = (int)((d[k] - lo) / span * 255.0f + 0.5f);
        fputc(b < 0 ? 0 : b > 255 ? 255 : b, f);
    }
    fclose(f);
    ps2_log("vk: depth written to %s (%ux%u)", path, w, h);
}

void ps2_diag_dump_buffers(const ps2_diag_buffers *b) {
    if (b->swap && b->swap_w && ps2_diag_want_swap()) {
        write_rgb("ps2_swapchain.ppm", b->swap, b->swap_w, b->swap_w, b->swap_h);
        ps2_log("vk: swapchain written to ps2_swapchain.ppm (%ux%u)",
                b->swap_w, b->swap_h);
    }
    if (b->depth && b->depth_w && ps2_diag_want_depth())
        write_depth("ps2_depth.pgm", b->depth, b->depth_w, b->depth_h);
    if (!ps2_diag_want_rts()) return;
    for (u32 i = 0; i < PS2_DIAG_RTS; i++) {
        char name[64];
        if (!b->rt[i]) continue;
        snprintf(name, sizeof name, "ps2_rt%u.ppm", i);
        write_rgb(name, b->rt[i], b->rt_w, b->rt_w, b->rt_h);
        ps2_log("vk: target %u written to %s (%ux%u)%s", i, name, b->rt_w,
                b->rt_h, i == b->shown ? "  <- displayed" : "");
        if (env_on("PS2_DUMP_ALPHA")) {
            snprintf(name, sizeof name, "ps2_rt%u_alpha.pgm", i);
            write_alpha(name, b->rt[i], b->rt_w, b->rt_h);
        }
    }
}
