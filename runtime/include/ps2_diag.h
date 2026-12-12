/* Developer tools.  Their code is in runtime/diag/ and is
 * built only with -DPS2_DIAG=ON; a normal build gets the empty functions in the
 * second half of this file, so callers need no #if. */
#ifndef PS2_DIAG_H
#define PS2_DIAG_H

#include "ps2_runtime.h"
#include "ps2_vk.h"

/* The decoded image a draw uses, for the draw log. */
typedef struct {
    int index;                      /* store slot, or -1 for none */
    const u8 *rgba;
    u32 w, h;
} ps2_diag_tex;

/* The read-back buffers of one screenshot, for the dumps. */
#define PS2_DIAG_RTS 32
typedef struct {
    const u8 *swap;                 /* the window */
    u32 swap_w, swap_h;
    const float *depth;             /* the depth of target 0 */
    u32 depth_w, depth_h;
    const u8 *rt[PS2_DIAG_RTS];     /* render targets, NULL if absent */
    u32 rt_w, rt_h, shown;
} ps2_diag_buffers;

typedef struct {                    /* one renderer pass, for the pace log */
    u64 end_ns, total_us, fence_us, acquire_us, record_us, submit_us, present_us;
    int shown, submitted;
    u32 fields, draws, verts;
    u64 uploads;
} ps2_diag_render_row;

#ifdef __cplusplus
extern "C" {
#endif

#if PS2_DIAG

/* ---- draw log and frame capture (ps2_diag_capture.c) ---- */
/* Any thread may ask; the graphics thread starts the capture. */
void ps2_diag_capture_request(void);        /* menu "Capture this scene" */
void ps2_diag_capture_scene(void);          /* the menu button */
/* Graphics thread: each recorded draw, and each present call. */
void ps2_diag_capture_draw(int topology, const ps2_vk_state *st,
                           const ps2_vk_vertex *v, int n, u32 depth_key,
                           int refl, int batch_start, const ps2_diag_tex *tex);
void ps2_diag_capture_present(void);

/* ---- screenshots and dumps (ps2_diag_shots.c) ---- */
void ps2_diag_shots_present(void);          /* graphics thread */
/* Renderer thread.  When due, the caller idles the device and hands over the
 * last copy of the window. */
int  ps2_diag_window_shot_due(u64 frames);
void ps2_diag_window_shot(u64 frames, const u8 *px, u32 w, u32 h,
                          int *depth_view_mode, int *depth_view_log);
/* Overrides: the setting, unless a test aid says otherwise. */
int  ps2_diag_ao(int configured);
int  ps2_diag_deband(int configured);
int  ps2_diag_hd_off(void);                 /* draw the original textures */
int  ps2_diag_depth_view_start(void);
int  ps2_diag_want_swap(void);
int  ps2_diag_want_depth(void);
int  ps2_diag_want_rts(void);
int  ps2_diag_no_overlay_shot(void);
int  ps2_diag_full_rt(void);
void ps2_diag_dump_buffers(const ps2_diag_buffers *b);

/* ---- frame pacing (ps2_diag_pace.c) ---- */
int  ps2_diag_pace_on(void);
void ps2_diag_pace_render(const ps2_diag_render_row *r);   /* renderer thread */
void ps2_diag_pace_game(u64 ns, u64 vblank, u32 draws, u32 verts, int pending);
int  ps2_diag_lockstep_due(void);                          /* per present call */
void ps2_diag_render_slow(void);
void ps2_diag_render_stall(void);

/* ---- watches (ps2_diag_gs.c) ---- */
int  ps2_diag_vram_watching(void);
void ps2_diag_vram_write(u64 frame, u32 off, u32 value, u32 psm, u32 base,
                         u32 bw, u32 x, u32 y);      /* bw 0: a transfer */
void ps2_diag_vram_transfer(u64 frame, u32 dbp, u32 dbw, u32 psm, u32 w, u32 h);
void ps2_diag_vram_clut(u64 frame, const u8 *vram, u32 tbp, u32 psm, u32 tw,
                        u32 th, u32 cbp);
void ps2_diag_vif_code(int unit, u32 code, const char *name);
int  ps2_diag_vu_watching(void);
int  ps2_diag_vu_step(const ps2_vu *vu, u32 pc);     /* 0: done watching */
void ps2_diag_mem_watch_init(void);
void ps2_diag_spr_write(u32 sadr, u32 qwc, u32 madr);

/* ---- option cycling (ps2_diag_cycles.c) ---- */
int  ps2_diag_timing_override(int which);           /* -1: none */
int  ps2_diag_trial_override(int which);
void ps2_diag_timing_cycle(unsigned long long field);
void ps2_diag_trial_cycle(unsigned long long field);
int  ps2_diag_upscale(int want, u64 frames);

/* ---- developer keys (ps2_diag_keys.c) ---- */
/* targets: a bit for each render target that exists. */
void ps2_diag_key(u32 key, int repeat, int *depth_mode, int *depth_pick,
                  u32 depth_auto, u32 targets);

#else

static inline void ps2_diag_capture_request(void) {}
static inline void ps2_diag_capture_scene(void) {}
static inline void ps2_diag_capture_draw(int topology, const ps2_vk_state *st,
        const ps2_vk_vertex *v, int n, u32 depth_key, int refl,
        int batch_start, const ps2_diag_tex *tex) {}
static inline void ps2_diag_capture_present(void) {}
static inline void ps2_diag_shots_present(void) {}
static inline int  ps2_diag_window_shot_due(u64 frames) { return 0; }
static inline void ps2_diag_window_shot(u64 frames, const u8 *px, u32 w, u32 h,
        int *depth_view_mode, int *depth_view_log) {}
static inline int  ps2_diag_ao(int configured) { return configured; }
static inline int  ps2_diag_deband(int configured) { return configured; }
static inline int  ps2_diag_hd_off(void) { return 0; }
static inline int  ps2_diag_depth_view_start(void) { return 0; }
static inline int  ps2_diag_want_swap(void) { return 0; }
static inline int  ps2_diag_want_depth(void) { return 0; }
static inline int  ps2_diag_want_rts(void) { return 0; }
static inline int  ps2_diag_no_overlay_shot(void) { return 0; }
static inline int  ps2_diag_full_rt(void) { return 0; }
static inline void ps2_diag_dump_buffers(const ps2_diag_buffers *b) {}
static inline int  ps2_diag_pace_on(void) { return 0; }
static inline void ps2_diag_pace_render(const ps2_diag_render_row *r) {}
static inline void ps2_diag_pace_game(u64 ns, u64 vblank, u32 draws, u32 verts,
        int pending) {}
static inline int  ps2_diag_lockstep_due(void) { return 0; }
static inline void ps2_diag_render_slow(void) {}
static inline void ps2_diag_render_stall(void) {}
static inline int  ps2_diag_vram_watching(void) { return 0; }
static inline void ps2_diag_vram_write(u64 frame, u32 off, u32 value, u32 psm,
        u32 base, u32 bw, u32 x, u32 y) {}
static inline void ps2_diag_vram_transfer(u64 frame, u32 dbp, u32 dbw, u32 psm,
        u32 w, u32 h) {}
static inline void ps2_diag_vram_clut(u64 frame, const u8 *vram, u32 tbp,
        u32 psm, u32 tw, u32 th, u32 cbp) {}
static inline void ps2_diag_vif_code(int unit, u32 code, const char *name) {}
static inline int  ps2_diag_vu_watching(void) { return 0; }
static inline int  ps2_diag_vu_step(const ps2_vu *vu, u32 pc) { return 0; }
static inline void ps2_diag_mem_watch_init(void) {}
static inline void ps2_diag_spr_write(u32 sadr, u32 qwc, u32 madr) {}
static inline int  ps2_diag_timing_override(int which) { return -1; }
static inline int  ps2_diag_trial_override(int which) { return -1; }
static inline void ps2_diag_timing_cycle(unsigned long long field) {}
static inline void ps2_diag_trial_cycle(unsigned long long field) {}
static inline int  ps2_diag_upscale(int want, u64 frames) { return want; }
static inline void ps2_diag_key(u32 key, int repeat, int *depth_mode,
        int *depth_pick, u32 depth_auto, u32 targets) {}

#endif

#ifdef __cplusplus
}
#endif

#endif
