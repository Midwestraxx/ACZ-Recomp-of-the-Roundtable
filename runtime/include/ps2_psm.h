/* AC Zero: opt-in post-stall manoeuvres (cobra, kulbit).
 *
 * Credit: the behaviour and the parameter set follow the PC mod "ACZ Enhanced
 * Gunplay" (maneuvers.dll / maneuvers.ini) by Volcano Water, Gamingroach and
 * SuperOstrich.  All credit to them; this is a separate implementation. */
#ifndef PS2_PSM_H
#define PS2_PSM_H

#ifdef __cplusplus
extern "C" {
#endif

typedef struct {
    float max_speed_kmh;     /* only below this speed can a manoeuvre start */
    float pitch_boost;       /* multiplies the base pitch rate while active */
    float base_pitch_deg_s;  /* the aircraft's stock pitch rate */
    float speed_drain;       /* fraction of speed lost per second */
    float speed_floor;       /* never drained below this fraction of the entry speed */
    float cobra_angle_deg;   /* 120 */
    float kulbit_angle_deg;  /* 360 */
    float max_time_s;        /* a manoeuvre is cut off after this long */
    float recover_time_s;    /* cobra: time to bring the nose back to level */
    float cooldown_s;        /* before the next manoeuvre */
    float pitch_threshold;   /* stick pull-up (0..1) that starts it */
    float speed_to_kmh;      /* game speed (units per field) to km/h */
    float lead_s;            /* with a measured pitch, stop commanding this long before the target (the game smooths its rate) */
    float kind;              /* 0: let go for a cobra, keep holding for a kulbit; 1: always a kulbit */
} psm_params;

enum { PSM_IDLE, PSM_ACTIVE, PSM_RECOVER, PSM_COOLDOWN };
enum { PSM_COBRA = 0, PSM_KULBIT = 1 };

typedef struct {
    int phase, kind;
    int latch;               /* the press that started it is still held */
    int released;            /* let go since the start: a cobra, not a kulbit */
    float t;                 /* seconds in this phase */
    float total;             /* seconds since the start */
    float angle;             /* degrees pitched so far by the manoeuvre (signed up) */
    float entry_speed;
    float angle0;            /* measured pitch when it started */
    float rate;              /* measured degrees per second */
} psm_state;

typedef struct {
    int combo;               /* accelerate and brake both held */
    float pull;              /* stick pull-up, 0..1 */
    float speed_kmh;
    float dt;                /* seconds */
    int   has_angle;         /* angle_deg is the aircraft's own measured pitch */
    float angle_deg;         /* continuous nose-up pitch, degrees */
} psm_in;

typedef struct {
    float pitch_delta_deg;   /* add to the aircraft's pitch (nose up positive) this step */
    float speed_scale;       /* multiply the aircraft's speed by this */
    int   active;            /* the manoeuvre owns the pitch this step */
    float pitch_cmd;         /* stick pitch for the game's own model: +1 up, -1 down */
    float rate_mul;          /* multiply the game's pitch rates by this */
} psm_out;

void psm_default_params(psm_params *p);
/* A flat {"key": number, ...} file; unknown keys are ignored, a missing file
 * leaves the defaults.  Returns the number of keys read, or -1. */
int  psm_load_params(psm_params *p, const char *path);
void psm_reset(psm_state *s);
void psm_step(const psm_params *p, psm_state *s, const psm_in *in, psm_out *out, int kind);

/* The runtime hook (ps2_psm_hook.c). */
void ps2_psm_attach(void);
int  ps2_psm_available(void);

#ifdef __cplusplus
}
#endif

#endif
