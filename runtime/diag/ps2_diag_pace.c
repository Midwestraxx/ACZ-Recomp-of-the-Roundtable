/* Frame pacing aids.
 *
 * PS2_PACE_LOG=1 writes out/pace_game.tsv (a row per present call) and
 * out/pace_render.tsv (a row per renderer pass).  Rows are buffered and written
 * about every two seconds; each file has one writer thread.
 * PS2_TEST_RENDER_SLOW=<ms> delays each renderer pass.
 * PS2_TEST_RENDER_STALL=<ms> holds the renderer that long every two seconds.
 * PS2_LOCKSTEP_FROM=<present> turns lockstep presenting on from that call. */
#include "ps2_diag.h"
#include "ps2_capture.h"
#include <SDL3/SDL_timer.h>
#include <stdio.h>
#include <stdlib.h>

static int env_number(const char *name) {
    const char *v = getenv(name);
    return v ? (int)strtol(v, NULL, 0) : -1;
}

/* Processor cycles used by the calling thread.  Windows' thread times only
 * advance on the timer tick, which badly miscounts a thread that works in short
 * bursts.  0 elsewhere. */
#ifdef _WIN32
__declspec(dllimport) int __stdcall QueryThreadCycleTime(void *, unsigned long long *);
__declspec(dllimport) void *__stdcall GetCurrentThread(void);
#endif
static unsigned long long thread_cycles(void) {
    unsigned long long c = 0;
#ifdef _WIN32
    QueryThreadCycleTime(GetCurrentThread(), &c);
#endif
    return c;
}

int ps2_diag_pace_on(void) {
    static int on = -1;
    if (on < 0) { const char *e = getenv("PS2_PACE_LOG"); on = e && atoi(e) != 0; }
    return on;
}

static FILE *pace_open(const char *path, const char *header) {
    static char buf[2][1 << 18];
    static int used;
    FILE *f;
    ps2_mkdir_p("out");
    f = fopen(path, "w");
    if (!f) return NULL;
    setvbuf(f, buf[__atomic_fetch_add(&used, 1, __ATOMIC_RELAXED) & 1], _IOFBF, sizeof buf[0]);
    fputs(header, f);
    return f;
}

void ps2_diag_pace_render(const ps2_diag_render_row *r) {
    static FILE *f;
    static u32 rows;
    if (!ps2_diag_pace_on()) return;
    if (!f) f = pace_open("out/pace_render.tsv",
        "end_ns\ttotal_us\tfence_us\tacquire_us\trecord_us\tsubmit_us\tpresent_us"
        "\tshown\tsubmitted\tfields\tdraws\tverts\tuploads\n");
    if (!f) return;
    fprintf(f, "%llu\t%llu\t%llu\t%llu\t%llu\t%llu\t%llu\t%d\t%d\t%u\t%u\t%u\t%llu\n",
            (unsigned long long)r->end_ns, (unsigned long long)r->total_us,
            (unsigned long long)r->fence_us, (unsigned long long)r->acquire_us,
            (unsigned long long)r->record_us, (unsigned long long)r->submit_us,
            (unsigned long long)r->present_us, r->shown, r->submitted,
            r->fields, r->draws, r->verts, (unsigned long long)r->uploads);
    if (++rows % 120u == 0u) fflush(f);
}

void ps2_diag_pace_game(u64 ns, u64 vblank, u32 draws, u32 verts, int pending) {
    static FILE *f;
    static u32 rows;
    if (!ps2_diag_pace_on()) return;
    if (!f) f = pace_open("out/pace_game.tsv",
                          "ns\tvblank\tdraws\tverts\tpending\tthread_cycles\n");
    if (!f) return;
    /* thread_cycles: of this (the graphics) thread so far. */
    fprintf(f, "%llu\t%llu\t%u\t%u\t%d\t%llu\n", (unsigned long long)ns,
            (unsigned long long)vblank, draws, verts, pending, thread_cycles());
    if (++rows % 120u == 0u) fflush(f);
}

int ps2_diag_lockstep_due(void) {
    static long long from = -2;
    static u64 calls;
    if (from == -2) {
        const char *e = getenv("PS2_LOCKSTEP_FROM");
        from = e ? atoll(e) : -1;
    }
    calls++;
    return from >= 0 && calls >= (u64)from;
}

void ps2_diag_render_slow(void) {
    static int ms = -2;
    if (ms == -2) ms = env_number("PS2_TEST_RENDER_SLOW");
    if (ms > 0) SDL_Delay((Uint32)ms);
}

void ps2_diag_render_stall(void) {
    static int ms = -1;
    static Uint64 next;
    Uint64 now;
    if (ms == -1) ms = env_number("PS2_TEST_RENDER_STALL");
    if (ms <= 0) return;
    now = SDL_GetTicks();
    if (now < next) return;
    next = now + 2000;
    ps2_log("vk: test stall, holding the renderer for %d ms", ms);
    SDL_Delay((Uint32)ms);
}
