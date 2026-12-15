/* Post-stall manoeuvre state machine and parameter table (pure logic, no game
 * access, so it is unit tested: tools/psm_test.c).
 *
 * Credit: behaviour and parameter set follow the PC mod "ACZ Enhanced Gunplay"
 * (maneuvers.dll / maneuvers.ini) by Volcano Water, Gamingroach and
 * SuperOstrich.  All credit to them. */
#include "ps2_psm.h"

#include <ctype.h>
#include <math.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

void psm_default_params(psm_params *p) {
    /* the PC mod's published defaults, kept in step with config/zero/psm.json */
    p->max_speed_kmh = 550.0f;
    p->pitch_boost = 3.6f;
    p->base_pitch_deg_s = 54.0f;
    p->speed_drain = 0.18f;
    p->speed_floor = 0.55f;
    p->cobra_angle_deg = 120.0f;
    p->kulbit_angle_deg = 360.0f;
    p->max_time_s = 6.0f;
    p->recover_time_s = 1.2f;
    p->cooldown_s = 1.0f;
    p->pitch_threshold = 0.5f;
    p->speed_to_kmh = 33.0f;   /* a HUD reading of 240 knots (444 km/h) is 13.5 per field */
    p->kind = 0.0f;
    p->lead_s = 0.11f;
}

static float *param_slot(psm_params *p, const char *k) {
    static const struct { const char *name; size_t off; } t[] = {
        { "max_speed_kmh", offsetof(psm_params, max_speed_kmh) },
        { "pitch_boost", offsetof(psm_params, pitch_boost) },
        { "base_pitch_deg_s", offsetof(psm_params, base_pitch_deg_s) },
        { "speed_drain", offsetof(psm_params, speed_drain) },
        { "speed_floor", offsetof(psm_params, speed_floor) },
        { "cobra_angle_deg", offsetof(psm_params, cobra_angle_deg) },
        { "kulbit_angle_deg", offsetof(psm_params, kulbit_angle_deg) },
        { "max_time_s", offsetof(psm_params, max_time_s) },
        { "recover_time_s", offsetof(psm_params, recover_time_s) },
        { "cooldown_s", offsetof(psm_params, cooldown_s) },
        { "pitch_threshold", offsetof(psm_params, pitch_threshold) },
        { "speed_to_kmh", offsetof(psm_params, speed_to_kmh) },
        { "kind", offsetof(psm_params, kind) },
        { "lead_s", offsetof(psm_params, lead_s) },
    };
    for (size_t i = 0; i < sizeof t / sizeof t[0]; i++)
        if (!strcmp(k, t[i].name)) return (float *)((char *)p + t[i].off);
    return NULL;
}

int psm_load_params(psm_params *p, const char *path) {
    FILE *f = fopen(path, "rb");
    if (!f) return -1;
    char buf[4096];
    size_t n = fread(buf, 1, sizeof buf - 1, f);
    fclose(f);
    buf[n] = 0;
    int got = 0;
    for (char *s = buf; (s = strchr(s, '"')) != NULL;) {
        char *e = strchr(s + 1, '"');
        if (!e) break;
        *e = 0;
        char *colon = strchr(e + 1, ':');
        if (!colon) break;
        char *vs = colon + 1;
        while (isspace((unsigned char)*vs)) vs++;
        if (*vs == '"') {                     /* a string value: skip it */
            char *q = strchr(vs + 1, '"');
            if (!q) break;
            s = q + 1;
            continue;
        }
        char *end;
        float v = strtof(vs, &end);
        float *slot = end != vs ? param_slot(p, s + 1) : NULL;
        if (slot) { *slot = v; got++; }
        s = end > vs ? end : vs + 1;
    }
    return got;
}

void psm_reset(psm_state *s) { memset(s, 0, sizeof *s); }

void psm_step(const psm_params *p, psm_state *s, const psm_in *in, psm_out *o, int kind) {
    o->pitch_delta_deg = 0.0f;
    o->speed_scale = 1.0f;
    o->active = 0;
    o->pitch_cmd = 0.0f;
    o->rate_mul = 1.0f;
    float dt = in->dt > 0.0f ? in->dt : 0.0f;
    s->t += dt;
    switch (s->phase) {
    case PSM_IDLE:
        if (!in->combo) s->latch = 0;      /* one manoeuvre per press */
        if (in->combo && !s->latch && in->pull >= p->pitch_threshold && in->speed_kmh <= p->max_speed_kmh) {
            s->phase = PSM_ACTIVE;
            s->kind = kind;
            s->t = s->total = s->angle = 0.0f;
            s->released = 0;
            s->entry_speed = in->speed_kmh;
            s->angle0 = in->has_angle ? in->angle_deg : 0.0f;
        } else {
            break;
        }
        /* fall through: the first step already acts */
    case PSM_ACTIVE: {
        if (!in->combo) s->released = 1;
        float target = s->kind == PSM_KULBIT ? p->kulbit_angle_deg : p->cobra_angle_deg;
        s->total += dt;
        float d = p->base_pitch_deg_s * p->pitch_boost * dt;
        if (in->has_angle) d = in->angle_deg - s->angle0 - s->angle;
        else if (s->angle + d > target) d = target - s->angle;
        if (in->has_angle && dt > 0.0f) s->rate = d / dt;
        s->angle += d;
        o->pitch_delta_deg = d;
        o->pitch_cmd = 1.0f;
        o->rate_mul = p->pitch_boost;
        o->active = 1;
        float scale = 1.0f - p->speed_drain * dt;
        float floor_speed = p->speed_floor * s->entry_speed;
        if (in->speed_kmh * scale < floor_speed)
            scale = in->speed_kmh > 0.0f ? floor_speed / in->speed_kmh : 1.0f;
        if (scale > 1.0f) scale = 1.0f;
        o->speed_scale = scale;
        float lead = in->has_angle && s->kind == PSM_KULBIT ? s->rate * p->lead_s : 0.0f;
        int done = s->angle + lead >= target || s->total >= p->max_time_s;
        if (done && s->kind == PSM_COBRA && !s->released && s->total < p->max_time_s) {
            /* still held at the top of the cobra: carry on round into a kulbit */
            s->kind = PSM_KULBIT;
            done = 0;
        }
        if (done) {
            /* a cobra comes back down; a kulbit has turned all the way round */
            s->phase = (s->kind == PSM_COBRA && s->angle > 0.0f) ? PSM_RECOVER : PSM_COOLDOWN;
            s->t = 0.0f;
            s->latch = 1;
        }
        break;
    }
    case PSM_RECOVER: {
        float left = p->recover_time_s - s->t + dt;   /* time left before this step */
        float frac = left > 0.0f ? dt / left : 1.0f;
        if (frac > 1.0f) frac = 1.0f;
        float d = in->has_angle ? in->angle_deg - s->angle0 - s->angle : -s->angle * frac;
        if (in->has_angle && dt > 0.0f) s->rate = d / dt;
        s->angle += d;
        o->pitch_delta_deg = d;
        o->pitch_cmd = -1.0f;
        o->rate_mul = p->pitch_boost;
        o->active = 1;
        /* with a measured angle the game's own rate smoothing lags, so allow twice the time */
        if (s->t >= p->recover_time_s * (in->has_angle ? 2.0f : 1.0f)
            || s->angle + (in->has_angle ? s->rate * p->lead_s : 0.0f) <= (in->has_angle ? 1.0f : 0.001f)) {
            s->phase = PSM_COOLDOWN;
            s->t = 0.0f;
        }
        break;
    }
    case PSM_COOLDOWN:
        if (s->t >= p->cooldown_s) { s->phase = PSM_IDLE; s->t = 0.0f; }
        break;
    }
}
