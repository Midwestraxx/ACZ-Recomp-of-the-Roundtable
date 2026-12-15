/* AC Zero: a wider field of view for the flight camera.
 *
 * The flight camera's update 0023CC00(camera) eases the camera's projection
 * distance (camera + 0x118) towards the current view's value each frame.  At
 * the end of the frame update 0023194C, the game copies it into the two
 * viewports (camera manager + 0xB70 and + 0xD30: width, height, distance,
 * near...) before building the projection with 00105698(viewport).  The manager
 * is the update's r19; the camera is manager + 0x16A0; the view is the byte at
 * manager + 0x1AA4 (0 HUD, 1 third person, 2 cockpit).
 *
 * After the camera update, for the player's camera in one of those three
 * views, the distance is shortened so the horizontal field of view grows by
 * the chosen number of degrees; before the next update the game's own value is
 * put back, so its easing never sees ours.  Cutscene, menu and hangar
 * cameras are left alone.
 *
 * The cockpit is made of pieces, and its draw 0012DD28(cockpit, ..., f12 = look
 * angle) shows or hides five of them (0x2E-0x32) by comparing the look angle
 * with six limits at cockpit + 0x810.  They suit the original field of view:
 * each side is hidden until the player looks 3 degrees towards it.  With a
 * wider view the gaps show, so the limits are opened during that draw and then
 * put back.
 *
 * Where to look was suggested by the PC mod "Ace Combat Zero FOV Control"
 * by 0x00Aro (per-view field of view kept by the camera); the PS2 addresses
 * and fields were measured in hidden runs. */
#include "ps2_fov.h"
#include "ps2_game.h"
#include "ps2_hook.h"
#include "ps2_settings.h"

#include <math.h>
#include <string.h>

#define FOV_BUILD_PROJECTION 0x00105698u
#define FOV_CAMERA_UPDATE    0x0023CC00u

#define MGR_VIEWPORT_A   0xB70u
#define MGR_VIEWPORT_B   0xD30u
#define MGR_CAMERA       0x16A0u
#define MGR_VIEW_MODE    0x1AA4u
#define CAM_DIST         0x118u
#define COCKPIT_DRAW     0x0012DD28u
#define COCKPIT_LIMITS   0x810u
#define VP_WIDTH         0x0u

static u32 player_mgr;            /* seen building the flight viewports */
static u32 entry_cam;             /* the camera of the update in progress */
static u32 wide_cam;              /* the camera holding our distance, or 0 */
static float game_dist, wide_dist;

static float rf(u32 a) { u32 w = ps2_r32(a); float f; memcpy(&f, &w, 4); return f; }
static void wf(u32 a, float f) { u32 w; memcpy(&w, &f, 4); ps2_w32(a, w); }

/* Only notes which manager owns the flight viewports. */
static int on_projection(ps2_ctx *ctx, void *user) {
    (void)user;
    u32 vp = ctx->r[4].uw[0], mgr = ctx->r[19].uw[0];
    if (vp == mgr + MGR_VIEWPORT_A || vp == mgr + MGR_VIEWPORT_B) player_mgr = mgr;
    return 0;
}

static int before_camera(ps2_ctx *ctx, void *user) {
    (void)user;
    entry_cam = ctx->r[4].uw[0];
    if (wide_cam && wide_cam == entry_cam && rf(wide_cam + CAM_DIST) == wide_dist)
        wf(wide_cam + CAM_DIST, game_dist);
    if (wide_cam == entry_cam) wide_cam = 0;
    return 0;
}

static int after_camera(ps2_ctx *ctx, void *user) {
    (void)ctx; (void)user;
    u32 cam = entry_cam, mgr = player_mgr;
    int extra = ps2_cfg.fov_extra;
    if (extra <= 0 || !mgr || cam != mgr + MGR_CAMERA) return 0;
    if (ps2_r8(mgr + MGR_VIEW_MODE) > 2u) return 0;
    float dist = rf(cam + CAM_DIST), width = rf(mgr + MGR_VIEWPORT_A + VP_WIDTH);
    if (!(dist > 1.0f) || !(width > 1.0f)) return 0;
    float half = 0.5f * width;
    float fov = 2.0f * atanf(half / dist) + (float)extra * 0.0174532925f;
    if (fov > 2.6179939f) fov = 2.6179939f;          /* 150 degrees at most */
    game_dist = dist;
    wide_dist = half / tanf(0.5f * fov);
    wide_cam = cam;
    wf(cam + CAM_DIST, wide_dist);
    return 0;
}

/* The cockpit's piece limits, opened while it is drawn, so every piece shows. */
static u32 open_cockpit;          /* address of the opened limits, or 0 */
static u32 saved_limit[6];

static int before_cockpit(ps2_ctx *ctx, void *user) {
    (void)user;
    static const float open[6] = { 1e6f, 1e6f, -1e6f, -1e6f, -1e6f, -1e6f };
    open_cockpit = 0;
    if (ps2_cfg.fov_extra <= 0) return 0;
    u32 limits = ctx->r[4].uw[0] + COCKPIT_LIMITS;
    for (u32 i = 0; i < 6; i++) {
        saved_limit[i] = ps2_r32(limits + 4u * i);
        wf(limits + 4u * i, open[i]);
    }
    open_cockpit = limits;
    return 0;
}

static int after_cockpit(ps2_ctx *ctx, void *user) {
    (void)ctx; (void)user;
    if (!open_cockpit) return 0;
    for (u32 i = 0; i < 6; i++) ps2_w32(open_cockpit + 4u * i, saved_limit[i]);
    open_cockpit = 0;
    return 0;
}

void ps2_fov_attach(void) {
    if (ps2_hook_init() != 0
        || ps2_hook_before(FOV_BUILD_PROJECTION, on_projection, NULL, 0, "fov") < 0
        || ps2_hook_before(FOV_CAMERA_UPDATE, before_camera, NULL, 0, "fov") < 0
        || ps2_hook_after(FOV_CAMERA_UPDATE, after_camera, NULL, 0, "fov") < 0
        || ps2_hook_before(COCKPIT_DRAW, before_cockpit, NULL, 0, "fov") < 0
        || ps2_hook_after(COCKPIT_DRAW, after_cockpit, NULL, 0, "fov") < 0)
        ps2_log("fov: not available (PS2_HOOK_ENTRIES=ON is needed)");
}
