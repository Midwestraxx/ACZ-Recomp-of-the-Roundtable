/* AC Zero: keep the game's own screen option at 16:9 while the setting asks
 * for it.  The menu hook is in ps2_aspect.c. */
#include <stdatomic.h>
#include <stdlib.h>

#include "ps2_game.h"
#include "ps2_runtime.h"
#include "ps2_settings.h"

/* AC Zero.  The option the game saves is the word at game data + 0x24: 0 4:3,
 * 1 16:9.  Its own setter (002BFED8) also keeps a byte in the object at
 * 3FFBA0, which the cameras read; that object is built on first use, shown by
 * the word at +0x40. */
#define ZERO_OPT_OBJECT  0x003B3814u   /* first word: the object's table */
#define ZERO_OPT_ASPECT  0x003B3834u
#define ZERO_CFG_MARK    0x003FFBE0u
#define ZERO_CFG_MARKV   0x003E46E8u
#define ZERO_CFG_ASPECT  0x003FFBC4u

static atomic_int zero_wide;

int ps2_zero_game_wide(void) { return atomic_load(&zero_wide); }

int ps2_zero_start_169(void) {
    static int env = -2;
    if (env == -2) {
        const char *e = getenv("PS2_GAME_169");
        env = e && *e ? *e != '0' : -1;
    }
    return env >= 0 ? env : ps2_cfg.game_169;
}

/* The option block, once the game has built it: -1 before. */
static int zero_option(void) {
    if (!PS2_GAME_ACZERO || !ps2_ram || !ps2_r32(ZERO_OPT_OBJECT)) return -1;
    u32 v = ps2_r32(ZERO_OPT_ASPECT);
    return v <= 1u ? (int)v : -1;
}

void ps2_zero_aspect_field(void) {
    static int shown = -2;
    int v = zero_option();
    if (v == 0 && ps2_zero_start_169() && !ps2_cfg.game_169_declined) {
        ps2_w32(ZERO_OPT_ASPECT, 1u);
        if (ps2_r32(ZERO_CFG_MARK) == ZERO_CFG_MARKV) ps2_w8(ZERO_CFG_ASPECT, 1u);
        ps2_log("aspect: the game's option was 4:3, set to 16:9");
        v = 1;
    }
    if (v != shown) {
        shown = v;
        if (v >= 0) ps2_log("aspect: the game's screen option is %s", v ? "16:9" : "4:3");
    }
    atomic_store(&zero_wide, v == 1);
}

void ps2_zero_aspect_menu_pick(unsigned value) {
    int old = zero_option();
    /* Only a change counts: the menu may set the value it already has. */
    if (old < 0 || value > 1u || (int)value == old) return;
    ps2_log("aspect: the game's menu changes the option to %s", value ? "16:9" : "4:3");
    if (ps2_cfg.game_169_declined == (value == 0u)) return;
    ps2_cfg.game_169_declined = value == 0u;
    ps2_settings_touch(PS2_CFG_SAVE);
}
