/* Unit test of the post-stall manoeuvre state machine and its parameter file.
 * Credit: behaviour follows the PC mod ACZ Enhanced Gunplay (Volcano Water,
 * Gamingroach, SuperOstrich). */
#include "ps2_psm.h"
#include <math.h>
#include <stdio.h>
#include <string.h>

static int fails;
#define CHECK(c, ...) do { if (!(c)) { printf("FAIL: " __VA_ARGS__); printf("\n"); fails++; } } while (0)

static void run(int kind, float speed, int combo, int hold, float pull, float *peak, float *end_angle,
                float *speed_out, int *steps_active) {
    psm_params p; psm_default_params(&p);
    psm_state s; psm_reset(&s);
    float angle = 0, v = speed;
    *peak = 0; *steps_active = 0;
    for (int i = 0; i < 60 * 20; i++) {
        psm_in in = { combo && i < hold, pull, v, 1.0f / 60.0f, 0, 0 };
        psm_out o;
        psm_step(&p, &s, &in, &o, kind);
        angle += o.pitch_delta_deg;
        v *= o.speed_scale;
        if (o.active) (*steps_active)++;
        if (angle > *peak) *peak = angle;
    }
    *end_angle = angle; *speed_out = v;
}

int main(int argc, char **argv) {
    float peak, end, v; int n;
    run(PSM_COBRA, 400, 1, 10, 1, &peak, &end, &v, &n);
    CHECK(fabsf(peak - 120.0f) < 0.5f, "a short press is a full cobra: peak %f", peak);
    CHECK(fabsf(end) < 0.5f, "cobra comes back level: %f", end);
    CHECK(v < 400 && v >= 400 * 0.55f - 0.1f, "cobra drains speed within the floor: %f", v);
    run(PSM_KULBIT, 400, 1, 60 * 4, 1, &peak, &end, &v, &n);
    CHECK(fabsf(peak - 360.0f) < 0.5f && fabsf(end - 360.0f) < 0.5f, "kulbit goes round: %f %f", peak, end);
    run(PSM_COBRA, 400, 1, 60 * 4, 1, &peak, &end, &v, &n);
    CHECK(fabsf(peak - 360.0f) < 0.5f && fabsf(end - 360.0f) < 0.5f, "held past the cobra: kulbit %f %f", peak, end);
    run(PSM_COBRA, 400, 1, 50, 1, &peak, &end, &v, &n);
    CHECK(fabsf(peak - 360.0f) < 0.5f, "a kulbit finishes after the buttons are let go: %f", peak);
    run(PSM_COBRA, 700, 1, 60 * 4, 1, &peak, &end, &v, &n);
    CHECK(peak == 0 && n == 0 && v == 700, "no start above max speed");
    run(PSM_COBRA, 400, 0, 60 * 4, 1, &peak, &end, &v, &n);
    CHECK(peak == 0 && n == 0, "no start without both buttons");
    run(PSM_COBRA, 400, 1, 60 * 4, 0.2f, &peak, &end, &v, &n);
    CHECK(peak == 0 && n == 0, "no start without pull-up");
    {   /* cooldown: a second manoeuvre is refused until it passes */
        psm_params p; psm_default_params(&p);
        psm_state s; psm_reset(&s);
        int starts = 0, was = 0;
        for (int i = 0; i < 60 * 8; i++) {
            psm_in in = { (i % 120) < 90, 1, 400, 1.0f / 60.0f, 0, 0 }; psm_out o;
            psm_step(&p, &s, &in, &o, PSM_COBRA);
            if (s.phase == PSM_ACTIVE && !was) starts++;
            was = s.phase == PSM_ACTIVE;
        }
        CHECK(starts == 2, "restarts after the cooldown: %d", starts);
    }
    {   psm_params p; psm_default_params(&p);
        psm_state s; psm_reset(&s);
        psm_in in = { 1, 1, 400, 1.0f / 60.0f, 0, 0 }; psm_out o;
        psm_step(&p, &s, &in, &o, PSM_COBRA);
        int steps = 0;
        in.combo = 0;
        psm_step(&p, &s, &in, &o, PSM_COBRA);      /* released at once: still a full cobra */
        while (s.phase != PSM_IDLE && steps++ < 2000) psm_step(&p, &s, &in, &o, PSM_COBRA);
        CHECK(s.phase == PSM_IDLE && steps < 600, "a released cobra finishes and recovers (%d)", steps);
    }
    {   /* with the aircraft's own measured pitch, driven by the command */
        for (int kind = 0; kind < 2; kind++) {
            psm_params p; psm_default_params(&p);
            psm_state s; psm_reset(&s);
            float pitch = 0, peak = 0, rate = 0;
            for (int i = 0; i < 60 * 12; i++) {
                psm_in in = { i < (kind ? 60 * 8 : 10), 1, 400, 1.0f / 60.0f, 1, pitch }; psm_out o;
                psm_step(&p, &s, &in, &o, kind);
                float want = (o.active ? o.pitch_cmd : 0.0f) * 54.0f * o.rate_mul;
                rate += (want - rate) * 0.15f;           /* the game smooths its rate */
                pitch += rate / 60.0f;
                if (pitch > peak) peak = pitch;
            }
            if (kind == 0)
                CHECK(peak > 115 && peak < 140 && fabsf(pitch) < 12, "measured cobra: peak %f end %f", peak, pitch);
            else
                CHECK(pitch > 355 && pitch < 380, "measured kulbit: end %f", pitch);
        }
    }
    {   /* the shipped table equals the compiled defaults */
        psm_params a, b; psm_default_params(&a); psm_default_params(&b);
        memset(&b, 0, sizeof b);
        int got = argc > 1 ? psm_load_params(&b, argv[1]) : -1;
        CHECK(got == 14, "psm.json keys read: %d", got);
        CHECK(!memcmp(&a, &b, sizeof a), "psm.json equals the defaults");
    }
    printf(fails ? "psm_test: %d failure(s)\n" : "psm_test: ok\n", fails);
    return fails != 0;
}
