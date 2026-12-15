#ifndef PS2_SETTINGS_H
#define PS2_SETTINGS_H

#ifdef __cplusplus
extern "C" {
#endif

enum {
    PS2_ACT_SELECT = 0, PS2_ACT_L3, PS2_ACT_R3, PS2_ACT_START,
    PS2_ACT_UP, PS2_ACT_RIGHT, PS2_ACT_DOWN, PS2_ACT_LEFT,
    PS2_ACT_L2, PS2_ACT_R2, PS2_ACT_L1, PS2_ACT_R1,
    PS2_ACT_TRIANGLE, PS2_ACT_CIRCLE, PS2_ACT_CROSS, PS2_ACT_SQUARE,
    PS2_ACT_LS_UP, PS2_ACT_LS_DOWN, PS2_ACT_LS_LEFT, PS2_ACT_LS_RIGHT,
    PS2_ACT_RS_UP, PS2_ACT_RS_DOWN, PS2_ACT_RS_LEFT, PS2_ACT_RS_RIGHT,
    PS2_ACT_COUNT
};
#define PS2_ACT_BUTTONS 16
#define PS2_BIND_SLOTS  2

#define PS2_PADBIND_AXIS          0x100
#define PS2_PADBIND_BUTTON(b)     ((int)(b) + 1)
#define PS2_PADBIND_AXISDIR(a, p) (PS2_PADBIND_AXIS | ((int)(a) << 1) | ((p) ? 1 : 0))

enum { PS2_PRESET_LOW, PS2_PRESET_MEDIUM, PS2_PRESET_HIGH, PS2_PRESET_ULTRA,
       PS2_PRESET_CUSTOM };
enum { PS2_TEXFILTER_GAME, PS2_TEXFILTER_NEAREST, PS2_TEXFILTER_BILINEAR };
enum { PS2_SCALE_NEAREST, PS2_SCALE_BILINEAR, PS2_SCALE_SHARP };
enum { PS2_WIN_WINDOWED, PS2_WIN_BORDERLESS, PS2_WIN_EXCLUSIVE };
enum { PS2_ASPECT_STRETCH, PS2_ASPECT_AUTO, PS2_ASPECT_4_3, PS2_ASPECT_16_9,
       PS2_ASPECT_CUSTOM };
enum { PS2_PRESENT_MAILBOX, PS2_PRESENT_FIFO, PS2_PRESENT_IMMEDIATE,
       PS2_PRESENT_FIFO_RELAXED };
enum { PS2_HUD_STRETCHED, PS2_HUD_CENTERED };
/* Controller layout: Modern swaps L1/L2, R1/R2 and Square/Select. */
enum { PS2_LAYOUT_CLASSIC, PS2_LAYOUT_MODERN };
#define PS2_INTERNAL_RES_MAX 8

/* AC Zero's missions are numbered 1..18; ps2_settings.ao_mission is indexed by number. */
#define PS2_AO_MISSIONS 18

typedef struct ps2_settings {
    int   preset;
    int   graphics_auto;   /* preset picked from the graphics card at each start */
    int   internal_res;
    int   tex_filter;
    int   anisotropy;
    int   deinterlace;
    int   fxaa;
    float sharpen;
    int   deband;        /* final picture: 0 off, 1 normal, 2 strong */
    /* [timing]: experiments; the defaults are the long-standing behaviour */
    int   graphics_wait;     /* sceGsSyncPath waits for the graphics thread */
    int   frames_ahead;      /* fields the graphics thread may run behind: 1 or 2 */
    int   graphics_thread;   /* separate graphics thread; read at start only */
    int   keep_skipped;      /* keep the draws of fields the renderer misses */
    int   ordered_display;   /* shown buffer chosen in graphics-queue order */
    /* [trial]: newer options; off by default except
     * the AC Zero replay jet fix */
    int   small_date_copies; /* destination-alpha copies cover only the draw */
    int   skip_tex_decode;   /* skip a texture conversion whose input is unchanged */
    int   jet_replay_fix;    /* AC Zero: slerps round toward zero */
    int   post_stall;        /* AC Zero: opt-in cobra/kulbit (post-stall manoeuvres) */
    int   ao;            /* 0 off, 1 on, 2 shading only (AC Zero experiment) */
    float ao_strength;   /* the most a pixel is darkened, 0..1 */
    float ao_mission[PS2_AO_MISSIONS + 1]; /* AC Zero: [ao_missions] multiplier of ao_strength
                                              for mission N (1..18); [0] unused */
    float aircraft_shine;   /* AC Zero: 1 as the game draws it, up to 3 */
    float floor_glints;     /* AC Zero hangar floor lamps: likewise */
    int   texture_replacements;   /* use files in texture_replacements */
    int   texture_budget_mb;      /* GPU memory for larger replacements */
    int   texture_max_scale;      /* largest side, times the original's */
    int   record_seen_textures;   /* write _index/<id>_seen.csv (ps2_texseen.h) */
    int   texture_pack_autoscan;  /* look for changed packs every few seconds */
    int   texture_panel_fix;      /* pack's pause-menu and radar shade: 0 as made,
                                     1 flat, 2 flat on the pause menu only */
    int   texture_ground_shade;   /* ground tiles keep the game's light and colour */
    int   scale_filter;
    float brightness;
    float contrast;
    float gamma;
    float saturation;
    int   window_mode;
    int   fullscreen_type;
    int   window_w, window_h;
    int   fs_w, fs_h;
    float fs_hz;
    int   aspect;
    float aspect_custom;
    int   integer_scale;
    int   widescreen;
    int   hud_layout;
    int   game_169;          /* AC Zero: start the game's own screen option at 16:9 */
    int   game_169_declined; /* 4:3 was picked in the game's menu since then */
    int   fov_extra;         /* AC Zero: degrees added to the flight camera's field of view, 0-30 */
    int   present_mode;
    int   fps_limit;
    int   show_fps;
    int   check_updates; /* ask GitHub at start whether a newer release exists */
    float ui_scale;
    int   block_input_in_menu;
    int   pad_layout;    /* PS2_LAYOUT_*: which swap the pad bindings carry */
    int   debug_hotkeys; /* F6-F10 debugging captures; off for players */
    int   audio_output;  /* 0 stereo, 1 5.1 upmix when the device has 6+ channels */
    int   game_sound_follow; /* AC Zero: the game's Sound option follows audio_output */
    int   key[PS2_ACT_COUNT][PS2_BIND_SLOTS];
    int   pad[PS2_ACT_COUNT][PS2_BIND_SLOTS];
    float deadzone;
    float axis_scale;
    float button_deadzone;
    int   invert[2];
} ps2_settings;

extern ps2_settings ps2_cfg;

/* The timing options in force.  An environment variable, as set by a launch
 * file or a test, wins over the setting; *_forced says so. */
enum { PS2_T_WAIT, PS2_T_AHEAD, PS2_T_THREAD, PS2_T_KEEP, PS2_T_ORDERED, PS2_T_COUNT };
int  ps2_timing(int which);
int  ps2_timing_forced(int which);
/* Once a field, from the graphics thread: log any change. */
void ps2_timing_poll(unsigned long long field);

/* The trial options in force, under the same rule: PS2_DATE_RECT, PS2_TEX_SKIP,
 * PS2_JET_FIX and PS2_PSM win over the setting.  All can change while
 * playing. */
enum { PS2_X_DATE, PS2_X_TEXSKIP, PS2_X_JETFIX, PS2_X_PSM, PS2_X_COUNT };
int  ps2_trial(int which);
int  ps2_trial_forced(int which);

/* AC Zero: the mission being played (1..18), read from the game's memory; 0
 * when none is known or in another game.  ps2_ao_mission_scale() is the
 * multiplier [ao_missions] gives the occlusion strength there (1 when none);
 * it logs when the mission or the result changes.  Graphics thread. */
#define PS2_ZERO_MISSION_ADDR 0x003BF73Cu   /* guest address */
int   ps2_zero_mission(void);
float ps2_ao_mission_scale(void);
/* Once a field, beside ps2_timing_poll: log any change. */
void ps2_trial_poll(unsigned long long field);

enum { PS2_CFG_SWAPCHAIN = 1, PS2_CFG_WINDOW = 2, PS2_CFG_SAMPLER = 4,
       PS2_CFG_FPS = 8, PS2_CFG_SAVE = 16 };

void ps2_settings_defaults(ps2_settings *s);
void ps2_settings_default_bindings(ps2_settings *s, int keyboard, int pad);
/* Moves the controller bindings to the given layout by swapping L1/L2, R1/R2
 * and Square/Select (both slots), whatever they are bound to; nothing happens
 * when s->pad_layout is that layout already. */
void ps2_settings_set_pad_layout(ps2_settings *s, int layout);
void ps2_settings_apply_preset(ps2_settings *s, int preset);
int  ps2_settings_preset_matches(const ps2_settings *s);
/* The renderer says which kind of graphics chip it uses (1 integrated). With
 * graphics_auto on, this applies High on a card with its own memory and
 * Medium on integrated graphics; later defaults (Reset) follow it too. */
void ps2_settings_set_gpu(int integrated);
int  ps2_settings_auto_preset(void);   /* the preset that picks, or -1 */
void ps2_settings_load(void);
void ps2_settings_save(void);
int  ps2_settings_save_pending(void);
void ps2_settings_disable_file(void);
const char *ps2_settings_path(void);
void ps2_settings_touch(int dirty);
int  ps2_settings_take_dirty(void);

const char *ps2_action_name(int act);
const char *ps2_key_name(int scancode);
const char *ps2_padbind_name(int code);

void ps2_settings_apply_game_patches(void);

/* AC Zero's own screen-size option.  The field step is
 * part of ps2_settings_apply_game_patches.  menu_pick is told what the game's
 * options menu is about to set (0 4:3, 1 16:9).  game_wide: the option now. */
void ps2_zero_aspect_field(void);
void ps2_zero_aspect_menu_pick(unsigned value);
int  ps2_zero_game_wide(void);
int  ps2_zero_start_169(void);      /* the setting, or PS2_GAME_169 */
void ps2_zero_aspect_attach(void);  /* hooks the menu's setter (ps2_aspect.c) */

/* AC Zero's own Sound option (Mono, Stereo, Surround), kept in step with the
 * speaker setting; part of ps2_settings_apply_game_patches. */
void ps2_zero_sound_field(void);
void ps2_zero_sound_menu_pick(unsigned value);
void ps2_zero_sound_attach(void);   /* hooks the menu's setter (ps2_aspect.c) */
int  ps2_zero_game_sound(void);     /* the option now: 0 mono, 1 stereo, 2 surround, -1 */
int  ps2_audio_surround_wanted(void);   /* ps2_audio.c */

float ps2_pad_axis_value(int raw, int positive);
void  ps2_pad_stick(float deadzone, float axis_scale, int invert, const float v[4],
                    unsigned char *x, unsigned char *y);
int   ps2_pad_trigger(float button_deadzone, float value, unsigned char *pressure);
int   ps2_pad_button(float button_deadzone, float value);

#ifdef __cplusplus
}
#endif

#endif
