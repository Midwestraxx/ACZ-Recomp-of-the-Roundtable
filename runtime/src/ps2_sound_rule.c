/* AC Zero: keep the game's own Sound option (Mono, Stereo, Surround) in step
 * with the speaker setting: Surround while the sound goes out as 5.1, Stereo
 * otherwise.  The aspect option next to it has its own rule (ps2_aspect_rule.c).
 *
 * The option the game saves is the word at game data + 0x28: 0 mono,
 * 1 stereo, 2 surround.  The game's setter (002842C0) writes it and passes it
 * on to the sound library, whose setter (002E5428) keeps a halfword that the
 * mixing reads.  The rule writes both, as that setter does.  A save load
 * copies the option in and sets the library from it; the options menu goes
 * through its own entry (003629B8, a1 = the value), watched in ps2_aspect.c, so that
 * a pick made there stays until the speakers change. */
#include "ps2_game.h"
#include "ps2_runtime.h"
#include "ps2_settings.h"

#define ZERO_OPT_OBJECT    0x003B3814u   /* first word: the option block is built */
#define ZERO_OPT_SOUND     0x003B3838u
#define ZERO_SND_MODE      0x00427D90u   /* the sound library's mode (s16) */

static volatile int zero_sound = -1;
static volatile int menu_pick = -1;     /* the last value the menu set */

int ps2_zero_game_sound(void) { return zero_sound; }

static const char *sound_name(int v) {
    return v == 0 ? "Mono" : v == 1 ? "Stereo" : "Surround";
}

/* The menu hook is in ps2_aspect.c. */
void ps2_zero_sound_menu_pick(unsigned value) { menu_pick = (int)value; }

void ps2_zero_sound_field(void) {
    static int want_was = -1, seen = -1;
    if (!ps2_ram || !ps2_r32(ZERO_OPT_OBJECT)) return;
    u32 opt = ps2_r32(ZERO_OPT_SOUND);
    u32 lib = ps2_r16(ZERO_SND_MODE);
    if (opt > 2u) return;
    if (ps2_cfg.game_sound_follow) {
        int want = ps2_audio_surround_wanted() ? 2 : 1;
        /* Set it on the first look, when the speakers change, and when the
         * option or the library changes other than by the menu: a load, or
         * the library starting up.  A menu pick stays. */
        int set = want != want_was
               || (((int)opt != seen || opt != lib) && (int)opt != menu_pick);
        if (want != want_was) menu_pick = -1;
        if (set && (opt != (u32)want || lib != (u32)want)) {
            if (opt != (u32)want)
                ps2_log("sound: the game's option was %s, set to %s to match the %s output",
                        sound_name((int)opt), sound_name(want), want == 2 ? "5.1" : "stereo");
            ps2_w32(ZERO_OPT_SOUND, (u32)want);
            ps2_w16(ZERO_SND_MODE, (u16)want);
            opt = (u32)want;
        }
        want_was = want;
    } else {
        want_was = -1;
    }
    if ((int)opt != seen) {
        seen = (int)opt;
        ps2_log("sound: the game's Sound option is %s%s", sound_name(seen),
                seen == menu_pick ? " (picked in the game's menu)" : "");
    }
    zero_sound = (int)opt;
}
