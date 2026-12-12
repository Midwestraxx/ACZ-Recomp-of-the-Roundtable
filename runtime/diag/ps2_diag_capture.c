/* A frame capture for looking at how the game draws something: every draw
 * between one present call and the next goes to <folder>/draws.tsv, with each
 * texture used (colour tex_N.ppm, alpha tex_N_a.ppm) and, for F12, a picture.
 * F12 and the menu's "Capture this scene" capture into captures/<date-time>/.
 * PS2_DRAWLOG=<present> does the same at a chosen present call, into drawlog/;
 * PS2_F12_AT=<present> presses F12 there.  Everything saved is game artwork.
 *
 * All state belongs to the graphics thread.  Another thread only raises one of
 * the two request flags. */
#include "ps2_diag.h"
#include "ps2_capture.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

static int key_request, scene_request;      /* atomic */

static u64 presents;
static long long capture_at = -2;           /* -2 until PS2_DRAWLOG is read */
static int scene_delay;                     /* present calls until a menu capture */
static int picture;
static u64 picture_at;
static char dir[96] = "drawlog";
static u8 done[65536 / 8];                  /* textures saved, by store slot */
static FILE *log;
static u32 serial;
static int logging;

void ps2_diag_capture_request(void) {
    __atomic_store_n(&key_request, 1, __ATOMIC_RELEASE);
}

void ps2_diag_capture_scene(void) {
    __atomic_store_n(&scene_request, 1, __ATOMIC_RELEASE);
}

static void start_capture(void) {
    char stamp[32];
    time_t now = time(NULL);
    strftime(stamp, sizeof stamp, "%Y%m%d-%H%M%S", localtime(&now));
    snprintf(dir, sizeof dir, "captures/%s", stamp);
    ps2_mkdir_p("captures");
    ps2_mkdir_p(dir);
    if (log) fclose(log);
    log = NULL;
    serial = 0;
    logging = 0;
    memset(done, 0, sizeof done);
    capture_at = (long long)presents + 1;
    picture = 1;
    picture_at = presents + 2u;
    ps2_log("drawlog: F12, capturing to '%s'", dir);
    printf("[F12] saving this frame to %s\n", dir);
}

void ps2_diag_capture_present(void) {
    static long long f12_at = -2;           /* PS2_F12_AT=<present>, for tests */
    presents++;
    if (f12_at == -2) {
        const char *e = getenv("PS2_F12_AT");
        f12_at = e ? atoll(e) : -1;
    }
    if (__atomic_exchange_n(&scene_request, 0, __ATOMIC_ACQ_REL)) scene_delay = 20;
    if (__atomic_exchange_n(&key_request, 0, __ATOMIC_ACQ_REL)
        || (f12_at >= 0 && presents == (u64)f12_at))
        start_capture();
    if (scene_delay > 0 && --scene_delay == 0) start_capture();
    if (picture && presents >= picture_at) {
        char path[160];
        picture = 0;
        snprintf(path, sizeof path, "%s/screen.ppm", dir);
        ps2_vk_screenshot(path);
    }
}

static void save_texture(const ps2_diag_tex *t) {
    char path[160];
    const u32 idx = (u32)t->index;
    if (idx >= sizeof done * 8u || (done[idx / 8] & (1u << (idx % 8)))) return;
    done[idx / 8] |= (u8)(1u << (idx % 8));
    if (!t->rgba) return;
    for (int alpha = 0; alpha < 2; alpha++) {
        snprintf(path, sizeof path, "%s/tex_%u%s.ppm", dir, idx,
                 alpha ? "_a" : "");
        FILE *f = fopen(path, "wb");
        if (!f) return;
        fprintf(f, "P6\n%u %u\n255\n", t->w, t->h);
        for (size_t i = 0; i < (size_t)t->w * t->h; i++)
            for (int c = 0; c < 3; c++) fputc(t->rgba[i * 4 + (alpha ? 3 : c)], f);
        fclose(f);
    }
}

void ps2_diag_capture_draw(int topology, const ps2_vk_state *st,
                           const ps2_vk_vertex *v, int n, u32 depth_key,
                           int refl, int batch_start, const ps2_diag_tex *t) {
    if (capture_at == -2) {
        const char *e = getenv("PS2_DRAWLOG");
        capture_at = e ? atoll(e) : -1;
    }
    /* Six present calls, ending on a batch boundary: some bring no new draws
     * and some only a few, so a shorter window can miss the whole frame. */
    if (logging && batch_start
        && presents >= (u64)capture_at + 6u) {
        logging = 0;
        fclose(log);
        log = NULL;
        capture_at = -1;
        ps2_log("drawlog: %u draws saved to '%s'", serial, dir);
        return;
    }
    if (capture_at < 0 || presents < (u64)capture_at || n <= 0
        || (!logging && !batch_start))
        return;
    if (!log) {
        logging = 1;
        char path[160];
        ps2_mkdir_p(dir);
        snprintf(path, sizeof path, "%s/draws.tsv", dir);
        log = fopen(path, "w");
        if (!log) { capture_at = -1; return; }
        fprintf(log, "n\tpresent\ttopo\tverts\trt\tfbpsm\tfbmask\tabe\tabcd\tfix"
                     "\tate\tatst\taref\tafail\tdate\tdatm\tfba\tztst\tzw"
                     "\ttme\ttex\ttexw\ttexh\ttexrt\ttfx\ttcc\ttexamin\ttexamax"
                     "\tvamin\tvamax\tx0\ty0\tx1\ty1\ts0\tt0\ts1\tt1\tdkey\trefl\tfge\tfogcol\tfmin\tfmax\tzmin\tzmax\n");
    }
    float x0 = 1e9f, y0 = 1e9f, x1 = -1e9f, y1 = -1e9f, a0 = 1e9f, a1 = -1e9f;
    float f0 = 1e9f, f1 = -1e9f, z0 = 1e9f, z1 = -1e9f;
    for (int i = 0; i < n; i++) {
        if (v[i].fog < f0) f0 = v[i].fog;
        if (v[i].fog > f1) f1 = v[i].fog;
        if (v[i].z < z0) z0 = v[i].z;
        if (v[i].z > z1) z1 = v[i].z;
    }
    float s0 = 1e9f, t0 = 1e9f, s1 = -1e9f, t1 = -1e9f;
    for (int i = 0; i < n; i++) {
        float q = st->fst || v[i].q == 0.0f ? 1.0f : v[i].q;
        float a = v[i].a, ts = v[i].s / q, tt = v[i].t / q;
        if (v[i].x < x0) x0 = v[i].x;
        if (v[i].x > x1) x1 = v[i].x;
        if (v[i].y < y0) y0 = v[i].y;
        if (v[i].y > y1) y1 = v[i].y;
        if (a < a0) a0 = a;
        if (a > a1) a1 = a;
        if (ts < s0) s0 = ts;
        if (ts > s1) s1 = ts;
        if (tt < t0) t0 = tt;
        if (tt > t1) t1 = tt;
    }
    int tex = t->index;
    int tamin = -1, tamax = -1;
    if (tex >= 0) {
        if (t->rgba) {
            tamin = 255; tamax = 0;
            for (size_t i = 0; i < (size_t)t->w * t->h; i++) {
                int a = t->rgba[i * 4 + 3];
                if (a < tamin) tamin = a;
                if (a > tamax) tamax = a;
            }
        }
        save_texture(t);
    }
    fprintf(log, "%u\t%llu\t%d\t%d\t%u\t%u\t%08x\t%d\t%u%u%u%u\t%u\t%d\t%u\t%u\t%u"
                 "\t%d\t%d\t%d\t%u\t%d\t%d\t%d\t%g\t%g\t%u\t%u\t%d\t%d\t%d"
                 "\t%g\t%g\t%.0f\t%.0f\t%.0f\t%.0f\t%.3f\t%.3f\t%.3f\t%.3f\t%x\t%d\t%d\t%06x\t%.4f\t%.4f\t%.8g\t%.8g\n",
            serial++, (unsigned long long)presents, topology, n, st->rt,
            st->fb_psm, st->fb_mask, st->abe, st->alpha_a, st->alpha_b,
            st->alpha_c, st->alpha_d, st->alpha_fix, st->ate, st->atst, st->aref,
            st->afail, st->date, st->datm, st->fba, st->zte ? st->ztst : 1u,
            st->zwrite, st->tme, tex, st->tex_w, st->tex_h, st->tex_rt, st->tfx,
            st->tcc, tamin, tamax, a0, a1, x0, y0, x1, y1, s0, t0, s1, t1,
            depth_key, refl, st->fge, st->fogcol, f0, f1, z0, z1);
    fflush(log);
}
