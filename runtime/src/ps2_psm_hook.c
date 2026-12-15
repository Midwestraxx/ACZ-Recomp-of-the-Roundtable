/* AC Zero: post-stall manoeuvres, the game side.
 *
 * Credit: the idea, the behaviour and the parameter set are from the PC mod
 * "ACZ Enhanced Gunplay" (maneuvers.dll / maneuvers.ini) by Volcano Water,
 * Gamingroach and SuperOstrich.  All credit to them.  This is a separate
 * implementation: it reads a few fields of the aircraft's flight block and
 * feeds the game's own flight update; it stores no game data.
 *
 * Hook: the game's flight update 0022ED78(block), called once a field for the
 * player aircraft from 00239C40 (return address 0023A004).  With the setting
 * off, or for any other caller, the hook returns 0 and the original runs. */
#include "ps2_psm.h"
#include "ps2_game.h"
#include "ps2_hle.h"
#include "ps2_hook.h"
#include "ps2_settings.h"

#include <math.h>
#include <stdio.h>
#include <string.h>

#define PSM_FLIGHT_FN   0x0022ED78u
#define PSM_PLAYER_RA   0x0023A004u

/* fields of the flight block (measured in a hidden run) */
#define F_PITCH_TABLE   0x3Cu    /* 8 floats, pitch rates in degrees per second */
#define F_EULER_PITCH   0x190u   /* radians, nose up positive */
#define F_EULER_B       0x194u   /* yaw; gains pi when the pitch has gone past vertical */
#define F_EULER_C       0x198u   /* roll; gains pi likewise */
#define F_VEL           0x1A0u   /* x, y, z; units per field */
#define F_PITCH_IN      0x210u   /* stick pitch, -1 forward .. +1 back */
#define F_SPEED         0x200u   /* units per field */

#define MAX_BANK_RAD    0.785f   /* 45 degrees: steeper, or inverted, and it does not start */
#define LEVEL_PER_FIELD 0.8f     /* bank kept each field while active: level in about 0.3 s */

#define BTN_L1 (1u << 10)
#define BTN_R1 (1u << 11)

static psm_params params;
static psm_state state;
static int hooked, log_all;
static float last_deg, cont_deg;
static int have_last;
static int setting_was = -1;

/* One press of L1+R1, for the log: whether it started a manoeuvre, and if
 * not, what was missing. */
static struct {
    int held, started, busy, banked;
    float secs, most_pull, least_speed, first_speed;
} press;

static int banked_now;

static const char *kind_name(int kind) { return kind == PSM_KULBIT ? "kulbit" : "cobra"; }

static void report(int was, const psm_in *in) {
    if (in->combo) {
        if (!press.held) {
            memset(&press, 0, sizeof press);
            press.held = 1;
            press.most_pull = -1.0f;
            press.least_speed = 1e9f;
            press.first_speed = in->speed_kmh;
        }
        press.secs += in->dt;
        if (banked_now && in->pull >= params.pitch_threshold) press.banked = 1;
        else if (in->pull > press.most_pull) press.most_pull = in->pull;
        if (in->speed_kmh < press.least_speed) press.least_speed = in->speed_kmh;
        if (!press.started && state.phase != PSM_IDLE && was != PSM_IDLE) press.busy = 1;
    }
    if (was == PSM_IDLE && state.phase == PSM_ACTIVE) {
        press.started = 1;
        ps2_log("psm: WORKED - %s started at %.0f km/h (%.0f kt), stick %.2f",
                kind_name(state.kind), in->speed_kmh, in->speed_kmh / 1.852f, in->pull);
    }
    if (was == PSM_ACTIVE && state.phase != PSM_ACTIVE) {
        const char *why = !in->combo ? "L1+R1 released"
                        : state.total >= params.max_time_s ? "time limit reached"
                        : "full angle reached";
        ps2_log("psm: pitched %.0f degrees in %.1f s (%s), now at %.0f km/h (%.0f kt)",
                state.angle, state.total, why, in->speed_kmh, in->speed_kmh / 1.852f);
    }
    if (was == PSM_RECOVER && state.phase == PSM_COOLDOWN)
        ps2_log("psm: nose back down, done");
    if (!in->combo && press.held) {
        press.held = 0;
        if (press.started || press.secs < 0.1f) return;
        char why[200];
        int n = 0;
        if (press.busy)
            n = snprintf(why, sizeof why, "the last manoeuvre was still finishing (wait about %.0f s)",
                         params.cooldown_s);
        else {
            if (press.least_speed > params.max_speed_kmh)
                n += snprintf(why + n, sizeof why - (size_t)n, "too fast (lowest %.0f km/h = %.0f kt, needs %.0f km/h = %.0f kt or less)",
                              press.least_speed, press.least_speed / 1.852f,
                              params.max_speed_kmh, params.max_speed_kmh / 1.852f);
            if (press.banked)
                n += snprintf(why + n, sizeof why - (size_t)n, "%sbanked more than 45 degrees",
                              n ? "; " : "");
            if (press.most_pull < params.pitch_threshold && !press.banked)
                n += snprintf(why + n, sizeof why - (size_t)n, "%sstick not pulled back far enough (most %.2f, needs %.2f)",
                              n ? "; " : "", press.most_pull, params.pitch_threshold);
            if (!n)
                snprintf(why, sizeof why, "slow enough and stick pulled, but not at the same moment");
        }
        ps2_log("psm: DID NOT WORK - L1+R1 held %.1f s from %.0f km/h (%.0f kt): %s", press.secs,
                press.first_speed, press.first_speed / 1.852f, why);
    }
}

static float rf(u32 a) { u32 w = ps2_r32(a); float f; memcpy(&f, &w, 4); return f; }
static void wf(u32 a, float f) { u32 w; memcpy(&w, &f, 4); ps2_w32(a, w); }

/* The pitch of the nose in degrees, nose up positive, from the game's Euler
 * angles, which flip to (pitch, pi, pi) once the nose is past vertical. */
static float nose_deg(u32 b) {
    float p = rf(b + F_EULER_PITCH);
    int flipped = fabsf(rf(b + F_EULER_C)) > 1.5f;   /* wings level at entry assumed */
    float t = flipped ? (p < 0.0f ? -3.14159265f - p : 3.14159265f - p) : p;
    return t * 57.2957795f;
}

/* Set the nose pitch (degrees, continuous, any value) in the game's Euler
 * angles: (pitch, yaw, roll) with pitch in -90..90, and yaw and roll gaining
 * pi when the nose is past vertical. */
static void set_nose_deg(u32 b, float deg) {
    while (deg > 180.0f) deg -= 360.0f;
    while (deg <= -180.0f) deg += 360.0f;
    float yaw = rf(b + F_EULER_B), roll = rf(b + F_EULER_C);
    int was = fabsf(roll) > 1.5f, now = fabsf(deg) > 90.0f;
    float r = deg * 0.0174532925f;
    float p = now ? (deg > 0.0f ? 3.14159265f - r : -3.14159265f - r) : r;
    if (was != now) {
        yaw += yaw > 0.0f ? -3.14159265f : 3.14159265f;
        roll += roll > 0.0f ? -3.14159265f : 3.14159265f;
    }
    wf(b + F_EULER_PITCH, p);
    wf(b + F_EULER_B, yaw);
    wf(b + F_EULER_C, roll);
}

static int on_flight(ps2_ctx *ctx, void *user) {
    (void)user;
    if (ctx->r[31].uw[0] == PSM_PLAYER_RA && ps2_trial(PS2_X_PSM) != setting_was) {
        setting_was = ps2_trial(PS2_X_PSM);
        ps2_log("psm: post-stall manoeuvres %s", setting_was ? "on" : "off");
        press.held = 0;
    }
    if (!ps2_trial(PS2_X_PSM) || ctx->r[31].uw[0] != PSM_PLAYER_RA) {
        have_last = 0;
        if (state.phase != PSM_IDLE) psm_reset(&state);
        return 0;
    }
    u32 b = ctx->r[4].uw[0];
    /* a continuous pitch: the Euler value wraps at 180 degrees */
    float deg = nose_deg(b);
    if (have_last) {
        float d = deg - last_deg;
        while (d > 180.0f) d -= 360.0f;
        while (d < -180.0f) d += 360.0f;
        cont_deg += d;
    } else {
        cont_deg = deg;
    }
    last_deg = deg;
    have_last = 1;

    float speed = rf(b + F_SPEED);
    psm_in in = { (ps2_pad_host[0].buttons & (BTN_L1 | BTN_R1)) == (BTN_L1 | BTN_R1),
                  rf(b + F_PITCH_IN), speed * params.speed_to_kmh, 1.0f / 60.0f, 1, cont_deg };
    /* The pitch boost works on the game's Euler angles, which are only a
     * clean nose-up rotation with the wings level; banked, the pull-up turns
     * into yaw and roll that swing wildly near vertical.  So a manoeuvre
     * starts only from within 45 degrees of level, and levels the wings. */
    banked_now = state.phase == PSM_IDLE && fabsf(rf(b + F_EULER_C)) > MAX_BANK_RAD;
    float pull = in.pull;
    if (banked_now) in.pull = 0.0f;       /* held, but no start */
    psm_out out;
    int was = state.phase;
    psm_step(&params, &state, &in, &out, params.kind >= 0.5f ? PSM_KULBIT : PSM_COBRA);
    in.pull = pull;
    if (log_all) report(was, &in);
    if (log_all > 1)
        ps2_log("psm: blk %08X phase %d->%d angle %.1f pitch %.1f speed %.0f km/h stick %.2f", b,
                was, state.phase, state.angle, cont_deg, in.speed_kmh, in.pull);
    if (!out.active && out.speed_scale == 1.0f) return 0;

    if (out.active) wf(b + F_PITCH_IN, out.pitch_cmd);
    ps2_hook_call_original(PSM_FLIGHT_FN, ctx);
    if (out.active && out.rate_mul != 1.0f) {
        /* the game's own rate limit is not the block's table (changing it did
         * nothing), so the boost is applied to what the game just did */
        float after = nose_deg(b), d = after - deg;
        while (d > 180.0f) d -= 360.0f;
        while (d < -180.0f) d += 360.0f;
        set_nose_deg(b, after + (out.rate_mul - 1.0f) * d);
    }
    if (out.active) {
        float r = rf(b + F_EULER_C);
        float base = fabsf(r) > 1.5f ? (r > 0.0f ? 3.14159265f : -3.14159265f) : 0.0f;
        wf(b + F_EULER_C, base + (r - base) * LEVEL_PER_FIELD);
    }
    if (out.speed_scale != 1.0f) {
        float v[3], mag;
        for (int i = 0; i < 3; i++) v[i] = rf(b + F_VEL + 4u * (u32)i);
        mag = sqrtf(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]);
        float sp = rf(b + F_SPEED);
        wf(b + F_SPEED, sp * out.speed_scale);
        if (sp > 0.0f && fabsf(mag - sp) < 0.05f * sp)   /* a velocity vector that is the speed */
            for (int i = 0; i < 3; i++) wf(b + F_VEL + 4u * (u32)i, v[i] * out.speed_scale);
    }
    return 1;
}

int ps2_psm_available(void) { return hooked; }

void ps2_psm_attach(void) {
    psm_default_params(&params);
    psm_reset(&state);
    const char *path = PS2_DEVENV("PS2_PSM_PARAMS");
    int n = psm_load_params(&params, path && *path ? path : "config/zero/psm.json");
    if (n >= 0) ps2_log("psm: %d parameters read", n);
    else if (path && *path) ps2_log("psm: parameter file %s not read, defaults used", path);
    /* PS2_PSM_LOG=1: one line per attempt, worked or not; 2: also every field */
    const char *lg = PS2_DEVENV("PS2_PSM_LOG");
    log_all = lg && *lg ? (*lg == '2' ? 2 : 1) : 0;
    hooked = ps2_hook_init() == 0
             && ps2_hook_replace(PSM_FLIGHT_FN, on_flight, NULL, 0, "psm") >= 0;
    if (hooked) ps2_log("psm: ready (L1+R1 and pull up, %.0f km/h = %.0f kt or slower)",
                        params.max_speed_kmh, params.max_speed_kmh / 1.852f);
    else ps2_log("psm: not available (hooks refused; PS2_HOOK_ENTRIES=ON is needed)");
}
