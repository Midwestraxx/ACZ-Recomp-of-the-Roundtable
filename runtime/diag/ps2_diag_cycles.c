/* Switch options during a run, for tests.  None of these writes the settings:
 * each is an override that the option's accessor reads.
 *
 * PS2_TIMING_CYCLE=<fields>    the timing options, every <fields>
 * PS2_TRIAL_CYCLE=<fields>     smaller copies, texture skip, tree edge fix
 * PS2_JET_FIX_CYCLE=<fields>   the replay jet fix only
 * PS2_UPSCALE_CYCLE=<frames>   internal resolution 1, 2, 4, 3 */
#include "ps2_diag.h"
#include "ps2_settings.h"
#include <stdlib.h>

static long every_of(long *cache, const char *name) {
    if (*cache < 0) {
        const char *e = getenv(name);
        *cache = e ? strtol(e, NULL, 0) : 0;
        if (*cache < 0) *cache = 0;
    }
    return *cache;
}

/* value + 1, so that 0 means no override */
static int timing[PS2_T_COUNT], trial[PS2_X_COUNT];

int ps2_diag_timing_override(int which) {
    return __atomic_load_n(&timing[which], __ATOMIC_RELAXED) - 1;
}

int ps2_diag_trial_override(int which) {
    return __atomic_load_n(&trial[which], __ATOMIC_RELAXED) - 1;
}

static void set(int *slot, unsigned value) {
    __atomic_store_n(slot, (int)value + 1, __ATOMIC_RELAXED);
}

void ps2_diag_timing_cycle(unsigned long long field) {
    static long cache = -1;
    const long every = every_of(&cache, "PS2_TIMING_CYCLE");
    if (every <= 0 || field % (unsigned long long)every != 0) return;
    const unsigned step = (unsigned)(field / (unsigned long long)every);
    set(&timing[PS2_T_WAIT], step & 1u);
    set(&timing[PS2_T_AHEAD], (step & 2u) ? 1u : 2u);
    set(&timing[PS2_T_KEEP], (step >> 2) & 1u);
    set(&timing[PS2_T_ORDERED], (step >> 3) & 1u);
}

void ps2_diag_trial_cycle(unsigned long long field) {
    static long cache = -1, jet_cache = -1;
    const long every = every_of(&cache, "PS2_TRIAL_CYCLE");
    const long jet = every_of(&jet_cache, "PS2_JET_FIX_CYCLE");
    if (every > 0) {
        const unsigned step = (unsigned)(field / (unsigned long long)every);
        set(&trial[PS2_X_DATE], step & 1u);
        set(&trial[PS2_X_TEXSKIP], (step >> 1) & 1u);
        set(&trial[PS2_X_AOHALO], (step >> 2) & 1u);
    }
    if (jet > 0)
        set(&trial[PS2_X_JETFIX],
            (unsigned)(field / (unsigned long long)jet) & 1u);
}

int ps2_diag_upscale(int want, u64 frames) {
    static long cache = -1;
    static const int steps[4] = { 1, 2, 4, 3 };
    const long every = every_of(&cache, "PS2_UPSCALE_CYCLE");
    return every > 0 ? steps[(frames / (u64)every) % 4u] : want;
}
