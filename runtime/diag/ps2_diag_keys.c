/* Developer keys, on with PS2_DEV_KEYS=1: F2 picks the depth buffer shown, F3
 * cycles the depth view, F5 cycles ambient occlusion (and saves the setting),
 * F12 captures the scene. */
#include "ps2_diag.h"
#include "ps2_settings.h"
#include <SDL3/SDL_keycode.h>
#include <stdlib.h>

static int keys_on(void) {
    static int on = -1;
    if (on < 0) {
        const char *e = getenv("PS2_DEV_KEYS");
        on = e && *e == '1';
    }
    return on;
}

void ps2_diag_key(u32 key, int repeat, int *depth_mode, int *depth_pick,
                  u32 depth_auto, u32 targets) {
    if (repeat || !keys_on()) return;
    if (key == SDLK_F3) {
        static const char *const n[] = { "off", "grey", "bands" };
        *depth_mode = (*depth_mode + 1) % 3;
        ps2_log("depth-view: %s", n[*depth_mode]);
    }
    if (key == SDLK_F5) {
        static const char *const n[] = { "off", "on", "occlusion only" };
        ps2_cfg.ao = (ps2_diag_ao(ps2_cfg.ao) + 1) % 3;
        ps2_settings_touch(PS2_CFG_SAVE);
        ps2_log("ao: %s", n[ps2_cfg.ao]);
    }
    if (key == SDLK_F2) {
        int i = *depth_pick;
        do i++;
        while (i < PS2_DIAG_RTS && !((targets >> i) & 1u));
        *depth_pick = i >= PS2_DIAG_RTS ? -1 : i;
        ps2_log("depth-view: buffer %d (-1 = choose; last chosen %u)",
                *depth_pick, depth_auto);
    }
    /* F12 is the player's screenshot key; frame capture is in the menu ("Capture
     * this scene") and F12_AT. */
}
