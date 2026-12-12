/* AC Zero: watch the game's own options menu set the screen size, so that a
 * pick of 4:3 there is respected (ps2_settings.c). */
#include "ps2_game.h"
#include "ps2_hook.h"
#include "ps2_settings.h"

/* The menu's aspect setter: a1 = 0 4:3, 1 16:9. */
#define ZERO_MENU_SET_ASPECT 0x00362FF0u

static int on_menu_set(ps2_ctx *ctx, void *user) {
    (void)user;
    ps2_zero_aspect_menu_pick(ctx->r[5].uw[0]);
    return 0;
}

void ps2_zero_aspect_attach(void) {
    if (!PS2_GAME_ACZERO) return;
    if (ps2_hook_init() != 0
        || ps2_hook_before(ZERO_MENU_SET_ASPECT, on_menu_set, NULL, 0, "aspect") < 0)
        ps2_log("aspect: the game's menu is not watched (PS2_HOOK_ENTRIES=ON is needed)");
}
