/* AC Zero: which mission is being played, and the ambient occlusion strength
 * it asks for.  The number is read from the game's own
 * memory; nothing else about the mission is used. */
#include "ps2_runtime.h"
#include "ps2_settings.h"
#include "ps2_game.h"

int ps2_zero_mission(void) {
#if PS2_GAME_ACZERO
    /* A word holding the mission's number counted from 0 (Mission 17 is 16).
     * It is set when a mission is chosen and kept until the next choice. */
    u32 m = ps2_r32(PS2_ZERO_MISSION_ADDR);
    return m < PS2_AO_MISSIONS ? (int)m + 1 : 0;
#else
    return 0;
#endif
}

float ps2_ao_mission_scale(void) {
    static int last_mission = -1;
    static float last_scale = -1.0f;
    const int m = ps2_zero_mission();
    const float scale = m ? ps2_cfg.ao_mission[m] : 1.0f;
    if (m != last_mission || scale != last_scale) {
        last_mission = m;
        last_scale = scale;
        if (PS2_GAME_ACZERO)
            ps2_log("ao: mission %d, strength %.2f (menu %.2f x mission %.2f)", m,
                    (double)(ps2_cfg.ao_strength * scale), (double)ps2_cfg.ao_strength,
                    (double)scale);
    }
    return scale;
}
