/* "Fix jet jumping in replays (experimental)".
 *
 * AC Zero has two orientation slerps, 001072E0 and 002C9608, both
 * (out, a, b, f12 = fraction) with Euler angle vectors.  Each takes
 * sqrt(1 - dot*dot) from an unclamped dot.  With the port's round-to-nearest
 * floats, dot can come out above 1 for nearly identical inputs and the result
 * is the zero rotation.  With the setting on, each of these two functions, and
 * what it calls, runs rounding toward zero, as the PS2's FPU and VUs do
 * (an approximation: IEEE chop is not bit-exact PS2 arithmetic).
 *
 * The rounding mode is the host thread's (MXCSR).  Each guest thread is its
 * own host thread, but a long guest function can be preempted: the vblank and
 * DMA handlers then run on this same thread.  ps2_preempt() therefore calls
 * ps2_jetfix_pause/resume around all it does.
 *
 * With the setting off and no counter, the hook returns at once and the
 * original runs with an unchanged context and rounding mode. */
#include "ps2_jetfix.h"
#include "ps2_game.h"
#include "ps2_hook.h"
#include "ps2_settings.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#if defined(__SSE__) || defined(__x86_64__)
#include <xmmintrin.h>
#define JF_SUPPORTED 1
#define JF_RC_MASK 0x6000u
#define JF_RC_CHOP 0x6000u
static unsigned jf_get_rc(void) { return _mm_getcsr() & JF_RC_MASK; }
static void jf_set_rc(unsigned rc) { _mm_setcsr((_mm_getcsr() & ~JF_RC_MASK) | rc); }
#else
#define JF_SUPPORTED 0
#define JF_RC_CHOP 0u
static unsigned jf_get_rc(void) { return 0; }
static void jf_set_rc(unsigned rc) { (void)rc; }
#endif

u64 ps2_kernel_vblank_count(void);

#define JF_FUNCS 2
static const u32 jf_addr[JF_FUNCS] = { 0x001072E0u, 0x002C9608u };
static int jf_hooked;

static __thread int jf_active;        /* this thread is rounding toward zero */
static __thread unsigned jf_outer;    /* and had this mode before */

/* ---- counter (PS2_JET_SLERP) ---------------------------------------------
 * Counted on the guest thread, so it is valid with the graphics thread on.
 * "near": inputs within 0.01 rad of each other and not near the zero
 * rotation; "zero": such a call that returned the zero rotation. */
#define JF_CALLERS 32
static int jf_count;                  /* PS2_JET_SLERP */
static struct {
    u32 fn, ra;
    u64 calls[2], near_[2], zero[2];  /* [fix off, fix on] */
} jf_row[JF_CALLERS];
static unsigned jf_rows;
static u64 jf_pauses, jf_bad_pause, jf_bad_inside, jf_bad_field, jf_fields;

int ps2_jetfix_pause(void) {
    if (!jf_active) return 0;
    jf_active = 0;
    jf_set_rc(jf_outer);
    if (jf_count) {
        jf_pauses++;
        if (jf_get_rc() != 0u) jf_bad_pause++;   /* not round-to-nearest */
    }
    return 1;
}

void ps2_jetfix_resume(int paused) {
    if (!paused) return;
    jf_outer = jf_get_rc();
    jf_set_rc(JF_RC_CHOP);
    jf_active = 1;
}

static void jf_call(u32 fn, ps2_ctx *ctx, int fix) {
    if (!fix) {
        ps2_hook_call_original(fn, ctx);
        return;
    }
    int was_active = jf_active;
    unsigned was_outer = jf_outer, mode = jf_get_rc();
    jf_outer = mode;
    jf_active = 1;
    jf_set_rc(JF_RC_CHOP);
    ps2_hook_call_original(fn, ctx);
    if (jf_count && jf_get_rc() != JF_RC_CHOP) jf_bad_inside++;
    jf_set_rc(mode);
    jf_active = was_active;
    jf_outer = was_outer;
}

static void jf_vec(u32 a, float *v) {
    for (int i = 0; i < 3; i++) {
        u32 w = ps2_r32(a + 4u * (u32)i);
        memcpy(&v[i], &w, 4);
    }
}

static int jf_replace(ps2_ctx *ctx, void *user) {
    u32 fn = (u32)(uintptr_t)user;
    int fix = JF_SUPPORTED && (jf_count == 2 || ps2_trial(PS2_X_JETFIX));
    if (!jf_count) {
        if (!fix) return 0;           /* the original, untouched */
        jf_call(fn, ctx, 1);
        return 1;
    }
    static FILE *log;
    static u64 bad_rows;
    u32 out = ctx->r[4].uw[0], ra = ctx->r[31].uw[0];
    float a[3], b[3], o[3], k = ctx->f[12].f;
    jf_vec(ctx->r[5].uw[0], a);       /* before the call: out may be a */
    jf_vec(ctx->r[6].uw[0], b);
    jf_call(fn, ctx, fix);
    jf_vec(out, o);
    int nearby = 1, zero = 1, turned = 0;
    for (int i = 0; i < 3; i++) {
        if (a[i] - b[i] > 0.01f || b[i] - a[i] > 0.01f) nearby = 0;
        if (o[i] > 0.001f || o[i] < -0.001f) zero = 0;
        if (a[i] > 0.1f || a[i] < -0.1f) turned = 1;
    }
    unsigned r = 0;
    while (r < jf_rows && (jf_row[r].fn != fn || jf_row[r].ra != ra)) r++;
    if (r == jf_rows && jf_rows < JF_CALLERS) {
        jf_row[r].fn = fn;
        jf_row[r].ra = ra;
        jf_rows++;
    }
    if (r < jf_rows) {
        jf_row[r].calls[fix]++;
        if (nearby && turned) jf_row[r].near_[fix]++;
        if (nearby && turned && zero) jf_row[r].zero[fix]++;
    }
    if (nearby && turned && zero) {
        if (!log) {
            log = fopen("out/jet_slerp.tsv", "w");
            if (log) fprintf(log, "vblank\tra\tk\ta0\ta1\ta2\tb0\tb1\tb2\to0\to1\to2\tout\tfn\tfix\n");
        }
        if (log && ++bad_rows <= 100000u) {
            fprintf(log, "%llu\t%08X\t%.9g",
                    (unsigned long long)ps2_kernel_vblank_count(), ra, k);
            fprintf(log, "\t%.9g\t%.9g\t%.9g\t%.9g\t%.9g\t%.9g\t%.9g\t%.9g\t%.9g\t%08X\t%08X\t%d\n",
                    a[0], a[1], a[2], b[0], b[1], b[2], o[0], o[1], o[2], out, fn, fix);
            fflush(log);
        }
    }
    return 1;
}

void ps2_jetfix_report(void) {
    if (!jf_count) return;
    u64 calls[2] = { 0, 0 }, near_[2] = { 0, 0 }, zero[2] = { 0, 0 };
    for (unsigned r = 0; r < jf_rows; r++) {
        ps2_log("jetfix: caller fn %08X ra %08X: off calls %llu near %llu zero %llu; "
                "on calls %llu near %llu zero %llu", jf_row[r].fn, jf_row[r].ra,
                (unsigned long long)jf_row[r].calls[0], (unsigned long long)jf_row[r].near_[0],
                (unsigned long long)jf_row[r].zero[0], (unsigned long long)jf_row[r].calls[1],
                (unsigned long long)jf_row[r].near_[1], (unsigned long long)jf_row[r].zero[1]);
        for (int i = 0; i < 2; i++) {
            calls[i] += jf_row[r].calls[i];
            near_[i] += jf_row[r].near_[i];
            zero[i] += jf_row[r].zero[i];
        }
    }
    ps2_log("jetfix: total at field %llu: off calls %llu near %llu zero %llu; on calls "
            "%llu near %llu zero %llu",
            (unsigned long long)ps2_kernel_vblank_count(),
            (unsigned long long)calls[0], (unsigned long long)near_[0],
            (unsigned long long)zero[0], (unsigned long long)calls[1],
            (unsigned long long)near_[1], (unsigned long long)zero[1]);
    ps2_log("jetfix: rounding checks: %llu preemptions inside fixed calls (%llu not "
            "back to nearest), %llu fixed calls left chop early, %llu of %llu fields "
            "delivered while not in nearest",
            (unsigned long long)jf_pauses, (unsigned long long)jf_bad_pause,
            (unsigned long long)jf_bad_inside, (unsigned long long)jf_bad_field,
            (unsigned long long)jf_fields);
}

void ps2_jetfix_field(void) {
    if (!jf_count) return;
    jf_fields++;
    if (jf_get_rc() != 0u) jf_bad_field++;
    if (jf_fields % 1800u == 0u) ps2_jetfix_report();
}

void ps2_jetfix_count_init(void) {
    const char *e = PS2_DEVENV("PS2_JET_SLERP");
    if (e) jf_count = atoi(e) > 0 ? (atoi(e) >= 2 ? 2 : 1) : 0;
}

int ps2_jetfix_available(void) { return jf_hooked; }

/* Hooks can only be attached once the guest can be (after the image loads).
 * They are attached whatever the setting says, so it can change while
 * playing. */
void ps2_jetfix_attach(void) {
    if (!PS2_GAME_ACZERO || !JF_SUPPORTED) return;
    int n = 0;
    if (ps2_hook_init() == 0)
        for (int i = 0; i < JF_FUNCS; i++)
            if (ps2_hook_replace(jf_addr[i], jf_replace, (void *)(uintptr_t)jf_addr[i],
                                 0, "jet-fix") >= 0)
                n++;
    jf_hooked = n == JF_FUNCS;
    if (!jf_hooked)
        ps2_log("jetfix: not available (hooks refused; PS2_HOOK_ENTRIES=ON is needed)");
    else if (jf_count)
        ps2_log("jetfix: counter on, mode %d", jf_count);
}
