#include "ps2_runtime.h"
#include "ps2_settings.h"
#include "ps2_game.h"
#include <SDL3/SDL.h>
#include <math.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

u8 *ps2_pt[PS2_PT_ENTRIES];
u8 *ps2_ram;
u8 *ps2_spr;
int ps2_audio_surround_wanted(void) { return 0; }
void ps2_log(const char *fmt, ...) {
    va_list ap;
    va_start(ap, fmt);
    vprintf(fmt, ap);
    va_end(ap);
    printf("\n");
}
u8   ps2_mmio_r8(u32 a) { (void)a; abort(); }
u16  ps2_mmio_r16(u32 a) { (void)a; abort(); }
u32  ps2_mmio_r32(u32 a) { (void)a; abort(); }
u64  ps2_mmio_r64(u32 a) { (void)a; abort(); }
void ps2_mmio_r128(ps2_reg128 *d, u32 a) { (void)d; (void)a; abort(); }
void ps2_mmio_w8(u32 a, u8 v) { (void)a; (void)v; abort(); }
void ps2_mmio_w16(u32 a, u16 v) { (void)a; (void)v; abort(); }
void ps2_mmio_w32(u32 a, u32 v) { (void)a; (void)v; abort(); }
void ps2_mmio_w64(u32 a, u64 v) { (void)a; (void)v; abort(); }
void ps2_mmio_w128(u32 a, const ps2_reg128 *v) { (void)a; (void)v; abort(); }

static int fails;
#define CHECK(c, ...) do { if (!(c)) { printf("FAIL: " __VA_ARGS__); printf("\n"); fails++; } } while (0)

static int feq(float a, float b) { return fabsf(a - b) < 1e-5f; }

enum { REF_UP, REF_RIGHT, REF_DOWN, REF_LEFT };
typedef struct {
    u8 rawInputs[4];
    u8 lx, ly;
    int lxInvert, lyInvert;
    float axisScale, axisDeadzone;
} ref_pad;

static float ref_clamp(float v, float lo, float hi) { return v < lo ? lo : v > hi ? hi : v; }

static void ref_set(ref_pad *p, int index, float value) {
    p->rawInputs[index] = (u8)ref_clamp(value * p->axisScale * 255.0f, 0.0f, 255.0f);
#define MERGE(pos, neg) ((p->rawInputs[pos] != 0) ? (127u + ((p->rawInputs[pos] + 1u) / 2u)) : (127u - (p->rawInputs[neg] / 2u)))
    p->lx = p->lxInvert ? MERGE(REF_LEFT, REF_RIGHT) : MERGE(REF_RIGHT, REF_LEFT);
    p->ly = p->lyInvert ? MERGE(REF_UP, REF_DOWN) : MERGE(REF_DOWN, REF_UP);
#undef MERGE
    const float dz = p->axisDeadzone;
    if (dz > 0.0f) {
#define MERGE_F(pos, neg) ((p->rawInputs[pos] != 0) ? ((float)p->rawInputs[pos] / 255.0f) : ((float)p->rawInputs[neg] / -255.0f))
        float posX = p->lxInvert ? MERGE_F(REF_LEFT, REF_RIGHT) : MERGE_F(REF_RIGHT, REF_LEFT);
        float posY = p->lyInvert ? MERGE_F(REF_UP, REF_DOWN) : MERGE_F(REF_DOWN, REF_UP);
#undef MERGE_F
        if (posX != 0.0f || posY != 0.0f) {
            const float theta = atan2f(posY, posX);
            const float dzX = cosf(theta) * dz;
            const float dzY = sinf(theta) * dz;
            const int inX = (posX < 0.0f) ? (posX > dzX) : (posX <= dzX);
            const int inY = (posY < 0.0f) ? (posY > dzY) : (posY <= dzY);
            if (inX && inY) p->lx = p->ly = 127;
        }
    }
}

static void ref_axis_event(ref_pad *p, int y_axis, int raw) {
    const float value = (float)raw / (raw < 0 ? 32768.0f : 32767.0f);
    ref_set(p, y_axis ? REF_DOWN : REF_RIGHT, ref_clamp(value > 0.0f ? value : 0.0f, 0.0f, 1.0f));
    ref_set(p, y_axis ? REF_UP : REF_LEFT, ref_clamp(value < 0.0f ? -value : 0.0f, 0.0f, 1.0f));
}

static void our_stick(float dz, float scale, int invert, int x, int y, u8 *ox, u8 *oy) {
    const float v[4] = { ps2_pad_axis_value(y, 0), ps2_pad_axis_value(y, 1),
                         ps2_pad_axis_value(x, 0), ps2_pad_axis_value(x, 1) };
    ps2_pad_stick(dz, scale, invert, v, ox, oy);
}

int main(void) {
    static u8 ram[PS2_RAM_SIZE];
    for (unsigned p = 0; p < PS2_RAM_SIZE / PS2_PAGE_SIZE; p++) ps2_pt[p] = ram + p * PS2_PAGE_SIZE;
    ps2_ram = ram;

    ps2_settings_defaults(&ps2_cfg);
    /* AC Zero ships High (3x, 8x anisotropic, sharp bilinear, sharpen 0.2),
     * borderless, debanding and the jet fix. */
    const int want_preset = PS2_PRESET_HIGH;
    CHECK(ps2_cfg.preset == want_preset, "defaults are not %s", "High");
    CHECK(ps2_cfg.window_mode == PS2_WIN_BORDERLESS
          && ps2_cfg.fullscreen_type == PS2_WIN_BORDERLESS, "window mode default");
    CHECK(ps2_cfg.graphics_wait == 0 && ps2_cfg.frames_ahead == 2 && ps2_cfg.graphics_thread == 1
          && ps2_cfg.keep_skipped == 0 && ps2_cfg.ordered_display == 0,
          "timing defaults are not the usual behaviour");
    CHECK(ps2_cfg.small_date_copies == 0 && ps2_cfg.skip_tex_decode == 0
          && ps2_cfg.jet_replay_fix == 1 && ps2_cfg.post_stall == 0 && ps2_cfg.check_updates == 1 && ps2_cfg.fov_extra == 0,
          "trial options are not off by default (jet fix on for AC Zero; post-stall off)");
    CHECK(ps2_cfg.ao == 1 && ps2_cfg.ao_strength > 0.349f && ps2_cfg.ao_strength < 0.351f,
          "ambient occlusion default is not on at 0.35");
    {   int ok = 1;
        for (int m = 1; m <= PS2_AO_MISSIONS; m++)
            ok &= feq(ps2_cfg.ao_mission[m], m >= 17 ? 0.5f : 1.0f);
        CHECK(ok, "per-mission occlusion defaults are not 0.5 for 17 and 18, 1 elsewhere");
        /* The mission word counts from 0 (Mission 17 is 16); anything else is "none". */
        u32 *word = (u32 *)(ram + PS2_ZERO_MISSION_ADDR);
        const u32 words[] = { 16, 17, 4, 18, 0xFFFFFFFFu };
        const int want_m[] = { 17, 18, 5, 0, 0 };
        const float want_s[] = { 0.5f, 0.5f, 1.0f, 1.0f, 1.0f };
        for (int i = 0; i < 5; i++) {
            *word = words[i];
            CHECK(ps2_zero_mission() == want_m[i]
                  && feq(ps2_ao_mission_scale(), want_s[i]),
                  "the mission word is not read as mission number - 1");
        }
        *word = 0;
    }
    CHECK(ps2_settings_preset_matches(&ps2_cfg) == want_preset, "defaults do not match their preset");
    CHECK(ps2_cfg.texture_budget_mb == -1, "HD texture memory is not automatic by default (%d)",
          ps2_cfg.texture_budget_mb);
    CHECK(ps2_cfg.anisotropy == 8 && ps2_cfg.deinterlace == 1
          && ps2_cfg.fxaa == 0 && ps2_cfg.deband == 1 && feq(ps2_cfg.sharpen, 0.2f) && ps2_cfg.scale_filter == PS2_SCALE_SHARP
          && ps2_cfg.aspect == PS2_ASPECT_AUTO
          && ps2_cfg.game_169 == 1 && ps2_cfg.game_sound_follow == 1
          && ps2_cfg.present_mode == PS2_PRESENT_MAILBOX
          && ps2_cfg.window_w == 1280 && ps2_cfg.window_h == 896 && ps2_cfg.widescreen == 0
          && ps2_cfg.internal_res == 3,
          "defaults differ from the expected ones");
    for (int i = 0; i <= PS2_PRESET_ULTRA; i++) {
        ps2_settings s;
        ps2_settings_defaults(&s);
        ps2_settings_apply_preset(&s, i);
        CHECK(ps2_settings_preset_matches(&s) == i, "preset %d does not round-trip", i);
    }
    {
        ps2_settings s;
        ps2_settings_defaults(&s);
        s.anisotropy = 2;                /* no preset uses 2x */
        CHECK(ps2_settings_preset_matches(&s) == PS2_PRESET_CUSTOM, "edited preset not Custom");
        static const int res[4] = { 1, 2, 3, 4 };
        for (int i = 0; i <= PS2_PRESET_ULTRA; i++) {
            ps2_settings_apply_preset(&s, i);
            CHECK(s.internal_res == res[i], "preset %d internal resolution %d", i, s.internal_res);
        }
        ps2_settings_apply_preset(&s, PS2_PRESET_HIGH);
        s.internal_res = 0;
        CHECK(ps2_settings_preset_matches(&s) == PS2_PRESET_CUSTOM, "Auto resolution kept High");
    }

    CHECK(ps2_cfg.key[PS2_ACT_CROSS][0] == SDL_SCANCODE_X && ps2_cfg.key[PS2_ACT_START][0] == SDL_SCANCODE_RETURN
          && ps2_cfg.key[PS2_ACT_LS_UP][0] == SDL_SCANCODE_W && ps2_cfg.key[PS2_ACT_LS_UP][1] == SDL_SCANCODE_KP_8,
          "default keyboard map");
    CHECK(ps2_cfg.pad[PS2_ACT_CROSS][0] == PS2_PADBIND_BUTTON(SDL_GAMEPAD_BUTTON_SOUTH)
          && ps2_cfg.pad[PS2_ACT_R1][0] == PS2_PADBIND_AXISDIR(SDL_GAMEPAD_AXIS_RIGHT_TRIGGER, 1)
          && ps2_cfg.pad[PS2_ACT_R2][0] == PS2_PADBIND_BUTTON(SDL_GAMEPAD_BUTTON_RIGHT_SHOULDER)
          && ps2_cfg.pad[PS2_ACT_SELECT][0] == PS2_PADBIND_BUTTON(SDL_GAMEPAD_BUTTON_WEST)
          && ps2_cfg.pad[PS2_ACT_LS_LEFT][0] == PS2_PADBIND_AXISDIR(SDL_GAMEPAD_AXIS_LEFTX, 0),
          "default controller map is not Modern");
    CHECK(ps2_cfg.debug_hotkeys == 0, "debugging keys are not off by default");
    {
        ps2_settings s;
        ps2_settings_defaults(&s);
        const int l1 = s.pad[PS2_ACT_L1][0], l2 = s.pad[PS2_ACT_L2][0], r1 = s.pad[PS2_ACT_R1][0],
                  r2 = s.pad[PS2_ACT_R2][0], sq = s.pad[PS2_ACT_SQUARE][0], se = s.pad[PS2_ACT_SELECT][0],
                  cross = s.pad[PS2_ACT_CROSS][0];
        CHECK(s.pad_layout == PS2_LAYOUT_MODERN, "default controller layout is not Modern");
        ps2_settings_set_pad_layout(&s, PS2_LAYOUT_MODERN);
        CHECK(s.pad[PS2_ACT_L1][0] == l1, "picking Modern again swapped back");
        ps2_settings_set_pad_layout(&s, PS2_LAYOUT_CLASSIC);
        CHECK(s.pad_layout == PS2_LAYOUT_CLASSIC && s.pad[PS2_ACT_L1][0] == l2 && s.pad[PS2_ACT_L2][0] == l1
              && s.pad[PS2_ACT_R1][0] == r2 && s.pad[PS2_ACT_R2][0] == r1
              && s.pad[PS2_ACT_SQUARE][0] == se && s.pad[PS2_ACT_SELECT][0] == sq
              && s.pad[PS2_ACT_CROSS][0] == cross, "Classic did not swap L1/L2, R1/R2, Square/Select back");
        ps2_settings default_map;
        memset(&default_map, 0, sizeof default_map);
        ps2_settings_default_bindings(&default_map, 0, 1);
        CHECK(!memcmp(s.pad, default_map.pad, sizeof s.pad), "Classic is not the PS2 map");
        ps2_settings_set_pad_layout(&s, PS2_LAYOUT_MODERN);
        CHECK(s.pad_layout == PS2_LAYOUT_MODERN && s.pad[PS2_ACT_L1][0] == l1 && s.pad[PS2_ACT_R2][0] == r2
              && s.pad[PS2_ACT_SQUARE][0] == sq, "Modern did not come back");
    }
    CHECK(ps2_cfg.deadzone == 0.0f && ps2_cfg.axis_scale == 1.33f && ps2_cfg.button_deadzone == 0.0f
          && ps2_cfg.invert[0] == 0 && ps2_cfg.invert[1] == 0,
          "analog defaults are not PCSX2's (PadTypes.h:102-106)");

    {
        ps2_settings a;
        ps2_settings_defaults(&a);
        a.anisotropy = 8; a.fxaa = 1; a.sharpen = 0.3f; a.deband = 2; a.graphics_wait = 1; a.frames_ahead = 1; a.graphics_thread = 0; a.keep_skipped = 1; a.ordered_display = 1; a.small_date_copies = 1; a.skip_tex_decode = 1; a.jet_replay_fix = 1; a.post_stall = 1; a.fov_extra = 25; a.scale_filter = PS2_SCALE_SHARP;
        a.brightness = -0.12f; a.gamma = 1.3f; a.window_mode = PS2_WIN_EXCLUSIVE;
        a.fullscreen_type = PS2_WIN_EXCLUSIVE; a.fs_w = 1920; a.fs_h = 1080; a.fs_hz = 143.98f;
        a.aspect = PS2_ASPECT_CUSTOM; a.aspect_custom = 2.1f; a.widescreen = 1; a.integer_scale = 1; a.game_169 = 1; a.game_169_declined = 1;
        a.present_mode = PS2_PRESENT_IMMEDIATE; a.fps_limit = 90; a.show_fps = 1; a.check_updates = 0; a.ui_scale = 1.25f;
        a.key[PS2_ACT_CROSS][1] = SDL_SCANCODE_SPACE;
        a.pad[PS2_ACT_R2][1] = PS2_PADBIND_BUTTON(SDL_GAMEPAD_BUTTON_RIGHT_SHOULDER);
        a.deadzone = 0.15f; a.axis_scale = 1.4f; a.button_deadzone = 0.2f;
        a.invert[0] = 2; a.invert[1] = 3;
        ps2_settings_set_pad_layout(&a, PS2_LAYOUT_MODERN);
        a.debug_hotkeys = 1;
        a.internal_res = 0;
        a.ao_mission[5] = 0.25f; a.ao_mission[17] = 0.75f; a.ao_mission[18] = 5.0f;
        a.preset = ps2_settings_preset_matches(&a);
        ps2_cfg = a;
        ps2_settings_save();
        memset(&ps2_cfg, 0, sizeof ps2_cfg);
        ps2_settings_load();
        ps2_settings *b = &ps2_cfg;
        CHECK(b->preset == a.preset && b->anisotropy == 8 && b->fxaa == 1 && b->deband == 2 && b->graphics_wait == 1 && b->frames_ahead == 1 && b->graphics_thread == 0 && b->keep_skipped == 1 && b->ordered_display == 1 && b->small_date_copies == 1 && b->skip_tex_decode == 1 && b->jet_replay_fix == 1 && b->post_stall == 1 && b->fov_extra == 25 && feq(b->sharpen, 0.3f)
              && b->scale_filter == PS2_SCALE_SHARP && feq(b->brightness, -0.12f) && feq(b->gamma, 1.3f),
              "graphics fields did not round-trip");
        CHECK(b->window_mode == PS2_WIN_EXCLUSIVE && b->fullscreen_type == PS2_WIN_EXCLUSIVE && b->fs_w == 1920
              && b->fs_h == 1080 && feq(b->fs_hz, 143.98f) && b->aspect == PS2_ASPECT_CUSTOM
              && feq(b->aspect_custom, 2.1f) && b->widescreen == 0 && b->game_169 == 1 && b->game_169_declined == 1
              && b->integer_scale == 1
              && b->present_mode == PS2_PRESENT_IMMEDIATE && b->fps_limit == 90 && b->show_fps == 1 && b->check_updates == 0
              && feq(b->ui_scale, 1.25f), "display fields did not round-trip");
        CHECK(b->internal_res == 0, "internal resolution did not round-trip (%d)", b->internal_res);
        CHECK(!memcmp(b->key, a.key, sizeof a.key) && !memcmp(b->pad, a.pad, sizeof a.pad),
              "bindings did not round-trip");
        CHECK(feq(b->deadzone, 0.15f) && feq(b->axis_scale, 1.4f) && feq(b->button_deadzone, 0.2f)
              && b->invert[0] == 2 && b->invert[1] == 3, "analog fields did not round-trip");
        CHECK(b->pad_layout == PS2_LAYOUT_MODERN && b->debug_hotkeys == 1,
              "controller layout or debugging keys did not round-trip");
        CHECK(feq(b->ao_mission[1], 1.0f) && feq(b->ao_mission[5], 0.25f) && feq(b->ao_mission[17], 0.75f)
              && feq(b->ao_mission[18], 2.0f), "per-mission occlusion did not round-trip (18 is clamped to 2)");
    }

    {
        /* graphics_auto: High on a card with its own memory, Medium on integrated
         * graphics, re-picked at each start until a graphics option is changed. */
        ps2_settings_defaults(&ps2_cfg);
        CHECK(ps2_cfg.graphics_auto == 1, "a new install does not pick its graphics");
        ps2_settings_set_gpu(1);
        CHECK(ps2_cfg.preset == PS2_PRESET_MEDIUM && ps2_cfg.internal_res == 2,
              "integrated graphics did not get Medium");
        ps2_settings_set_gpu(0);
        CHECK(ps2_cfg.preset == PS2_PRESET_HIGH && ps2_cfg.internal_res == 3,
              "a graphics card did not get High");
        ps2_settings_set_gpu(1);
        ps2_settings_defaults(&ps2_cfg);
        CHECK(ps2_cfg.preset == PS2_PRESET_MEDIUM && ps2_cfg.graphics_auto == 1,
              "Reset on integrated graphics is not Medium");
        ps2_settings_save();
        ps2_settings_load();
        ps2_settings_set_gpu(0);
        CHECK(ps2_cfg.graphics_auto == 1 && ps2_cfg.preset == PS2_PRESET_HIGH,
              "a saved automatic choice did not follow the graphics card");
        ps2_cfg.internal_res = 4;
        ps2_settings_save();
        CHECK(ps2_cfg.graphics_auto == 0, "a changed graphics option kept the automatic choice");
        ps2_settings_load();
        ps2_settings_set_gpu(1);
        CHECK(ps2_cfg.internal_res == 4 && ps2_cfg.graphics_auto == 0,
              "a chosen setting was replaced by the automatic one");
        FILE *f = fopen(ps2_settings_path(), "w");
        fprintf(f, "[graphics]\ninternal_resolution = 1\n");
        fclose(f);
        ps2_settings_load();
        ps2_settings_set_gpu(0);
        CHECK(ps2_cfg.graphics_auto == 0 && ps2_cfg.internal_res == 1,
              "a settings file without graphics_auto lost its graphics");
        ps2_settings_set_gpu(0);         /* later defaults are a card's (High) */
    }

    {
        /* a file from before controller_layout existed, with the swap done by hand */
        ps2_settings a;
        ps2_settings_defaults(&a);
        ps2_settings_set_pad_layout(&a, PS2_LAYOUT_MODERN);
        const int l1 = a.pad[PS2_ACT_L1][0];
        a.pad_layout = PS2_LAYOUT_CLASSIC;
        ps2_cfg = a;
        ps2_settings_save();
        ps2_settings_load();
        CHECK(ps2_cfg.pad_layout == PS2_LAYOUT_MODERN && ps2_cfg.pad[PS2_ACT_L1][0] == l1,
              "hand-swapped bindings were not read as the Modern layout");
        ps2_settings_default_bindings(&ps2_cfg, 0, 1);
        ps2_cfg.pad_layout = PS2_LAYOUT_MODERN;
        ps2_settings_save();
        ps2_settings_load();
        CHECK(ps2_cfg.pad_layout == PS2_LAYOUT_CLASSIC, "default bindings were not read as the Classic layout");
        ps2_cfg.pad[PS2_ACT_SQUARE][0] = PS2_PADBIND_BUTTON(SDL_GAMEPAD_BUTTON_BACK);
        ps2_cfg.pad[PS2_ACT_SELECT][0] = PS2_PADBIND_BUTTON(SDL_GAMEPAD_BUTTON_WEST);
        ps2_settings_save();
        ps2_settings_load();
        CHECK(ps2_cfg.pad_layout == PS2_LAYOUT_CLASSIC, "a part-swapped map changed the stored layout");
    }

    {
        FILE *f = fopen(ps2_settings_path(), "w");
        fprintf(f, "[graphics]\nanisotropy = 7\npreset = 3\n[display]\nwindow_width = 10\naspect = 99\n"
                   "[analog]\ndeadzone = 5\naxis_scale = -4\nbutton_deadzone = -1\ninvert_left = 9\n"
                   "[keyboard]\ncross = 999999 -3\n");
        fclose(f);
        ps2_settings_load();
        CHECK(ps2_cfg.anisotropy == 0 && ps2_cfg.window_w == 320 && ps2_cfg.aspect == 4
              && ps2_cfg.key[PS2_ACT_CROSS][0] == 0 && ps2_cfg.key[PS2_ACT_CROSS][1] == 0,
              "hand-edited values were not clamped");
        CHECK(feq(ps2_cfg.deadzone, 1.0f) && feq(ps2_cfg.axis_scale, 0.01f)
              && ps2_cfg.button_deadzone == 0.0f && ps2_cfg.invert[0] == 3,
              "hand-edited analog values were not clamped to PCSX2's ranges");
        /* anisotropy 7 is clamped to 0, which leaves AC Zero's High fields as Custom */
        CHECK(ps2_cfg.preset == PS2_PRESET_CUSTOM,
              "a preset name that the fields contradict was kept (%d)",
              ps2_cfg.preset);
        f = fopen(ps2_settings_path(), "w");
        fprintf(f, "[graphics]\ninternal_resolution = 99\n");
        fclose(f);
        ps2_settings_load();
        CHECK(ps2_cfg.internal_res == PS2_INTERNAL_RES_MAX && ps2_cfg.preset == PS2_PRESET_CUSTOM,
              "internal resolution 99 was not clamped (%d)", ps2_cfg.internal_res);
        f = fopen(ps2_settings_path(), "w");
        fprintf(f, "[graphics]\ninternal_resolution = -3\n");
        fclose(f);
        ps2_settings_load();
        CHECK(ps2_cfg.internal_res == 0, "internal resolution -3 was not clamped (%d)", ps2_cfg.internal_res);
    }

    {
        FILE *f = fopen(ps2_settings_path(), "w");
        fprintf(f, "[analog]\nleft_shape = 0\nleft_deadzone = 0.268\nright_deadzone = 0.527\n"
                   "left_invert_x = 1\nleft_invert_y = 0\nright_invert_y = 1\n"
                   "trigger_press = 0.24\nstick_as_button = 0.5\n");
        fclose(f);
        ps2_settings_load();
        CHECK(ps2_cfg.deadzone == 0.0f && ps2_cfg.axis_scale == 1.33f && ps2_cfg.button_deadzone == 0.0f,
              "an old dead zone key changed the PCSX2 settings");
        CHECK(ps2_cfg.invert[0] == 1 && ps2_cfg.invert[1] == 2,
              "old per-stick inverts did not carry over (%d, %d)", ps2_cfg.invert[0], ps2_cfg.invert[1]);
    }

    {
        static const float dzs[] = { 0.0f, 0.1f, 0.25f, 0.5f, 1.0f };
        static const float scales[] = { 0.5f, 1.0f, 1.33f, 2.0f };
        long compared = 0, differ = 0, order = 0;
        for (size_t a = 0; a < sizeof dzs / sizeof dzs[0]; a++)
        for (size_t b = 0; b < sizeof scales / sizeof scales[0]; b++)
        for (int inv = 0; inv < 4; inv++)
        for (int i = 0; i < 256; i++)
        for (int j = 0; j < 256; j++) {
            int x = -32768 + i * 257, y = -32768 + j * 257;
            ref_pad r = { {0}, 127, 127, inv & 1, (inv & 2) != 0, scales[b], dzs[a] };
            u8 ox, oy;
            ref_axis_event(&r, 0, x);
            ref_axis_event(&r, 1, y);
            our_stick(dzs[a], scales[b], inv, x, y, &ox, &oy);
            compared++;
            if (ox != r.lx || oy != r.ly) {
                if (!differ)
                    printf("first difference: dead zone %.2f scale %.2f invert %d at (%d, %d): "
                           "PCSX2 %u,%u, ours %u,%u\n", (double)dzs[a], (double)scales[b], inv,
                           x, y, r.lx, r.ly, ox, oy);
                differ++;
            }
            if ((i + j) % 17 == 0) {
                ref_pad q = { {0}, 127, 127, inv & 1, (inv & 2) != 0, scales[b], dzs[a] };
                ref_axis_event(&q, 1, y);
                ref_axis_event(&q, 0, x);
                if (q.lx != r.lx || q.ly != r.ly) order++;
            }
        }
        printf("stick: %ld positions and settings compared with PCSX2, %ld differ, "
               "%ld depend on event order\n", compared, differ, order);
        CHECK(differ == 0, "the stick model differs from PCSX2's");
        CHECK(order == 0, "PCSX2's result depended on event order");
    }

    {
        u8 x, y, p;
        CHECK(ps2_pad_axis_value(-32768, 0) == 1.0f && ps2_pad_axis_value(32767, 1) == 1.0f
              && ps2_pad_axis_value(-1, 1) == 0.0f && ps2_pad_axis_value(16384, 0) == 0.0f,
              "axis values");
        our_stick(0.0f, 1.33f, 0, 0, 0, &x, &y);
        CHECK(x == 127 && y == 127, "centre is not 0x7F (%u, %u)", x, y);
        our_stick(0.0f, 1.33f, 0, 32767, 32767, &x, &y);
        CHECK(x == 255 && y == 255, "right and down (%u, %u)", x, y);
        our_stick(0.0f, 1.33f, 0, -32768, -32768, &x, &y);
        CHECK(x == 0 && y == 0, "left and up (%u, %u)", x, y);
        our_stick(0.0f, 1.33f, 0, 16384, 0, &x, &y);
        CHECK(x == 212 && y == 127, "half right at 133%% (%u)", x);
        our_stick(0.0f, 1.33f, 0, 24700, 0, &x, &y);
        CHECK(x == 255, "133%% does not saturate by 75.4%% of travel (%u)", x);
        our_stick(0.25f, 1.0f, 0, 6553, 0, &x, &y);
        CHECK(x == 127 && y == 127, "20%% inside a 25%% dead zone (%u)", x);
        our_stick(0.25f, 1.0f, 0, 9830, 0, &x, &y);
        CHECK(x == 165, "30%% outside a 25%% dead zone is not passed on unscaled (%u)", x);
        our_stick(0.25f, 1.0f, 0, 6553, 6553, &x, &y);
        CHECK(x == 152 && y == 152, "the dead zone is not radial (%u, %u)", x, y);
        our_stick(0.0f, 1.33f, 1, 32767, 32767, &x, &y);
        CHECK(x == 0 && y == 255, "invert left/right (%u, %u)", x, y);
        our_stick(0.0f, 1.33f, 2, 32767, 32767, &x, &y);
        CHECK(x == 255 && y == 0, "invert up/down (%u, %u)", x, y);
        {
            const float both[4] = { 1.0f, 1.0f, 1.0f, 1.0f };
            ps2_pad_stick(0.0f, 1.33f, 0, both, &x, &y);
            CHECK(x == 255 && y == 255, "opposing directions (%u, %u)", x, y);
        }

        CHECK(ps2_pad_trigger(0.0f, 0.5f, &p) == 1 && p == 127, "half trigger (%u)", p);
        CHECK(ps2_pad_trigger(0.0f, 0.0f, &p) == 0 && p == 0, "released trigger");
        CHECK(ps2_pad_trigger(0.0f, 1.0f / 32767.0f, &p) == 1 && p == 0, "a trigger is held above zero");
        CHECK(ps2_pad_trigger(0.6f, 0.5f, &p) == 0 && p == 0, "trigger inside its dead zone");
        CHECK(ps2_pad_trigger(0.6f, 0.7f, &p) == 1 && p == 178, "trigger past its dead zone (%u)", p);
        CHECK(ps2_pad_button(0.0f, 1.0f) == 1 && ps2_pad_button(0.0f, 0.0f) == 0, "button");
        CHECK(ps2_pad_button(0.5f, 0.4f) == 0 && ps2_pad_button(0.5f, 0.5f) == 1, "button dead zone");
    }

    {
        ps2_settings d;
        ps2_settings_defaults(&d);
        CHECK(d.record_seen_textures == 0 && d.texture_pack_autoscan == 0,
              "texture pack options are not off by default");
        ps2_settings_defaults(&ps2_cfg);
        ps2_cfg.record_seen_textures = 1;
        ps2_cfg.texture_pack_autoscan = 1;
        ps2_settings_save();
        ps2_settings_defaults(&ps2_cfg);
        ps2_settings_load();
        CHECK(ps2_cfg.record_seen_textures == 1 && ps2_cfg.texture_pack_autoscan == 1,
              "texture pack options did not survive a save and load");
        FILE *f = fopen(ps2_settings_path(), "w");
        fprintf(f, "[graphics]\nrecord_seen_textures = 7\ntexture_pack_autoscan = -2\n");
        fclose(f);
        ps2_settings_load();
        CHECK(ps2_cfg.record_seen_textures == 1 && ps2_cfg.texture_pack_autoscan == 0,
              "texture pack options were not clamped (%d, %d)", ps2_cfg.record_seen_textures,
              ps2_cfg.texture_pack_autoscan);
    }
    {
        ps2_settings d;
        ps2_settings_defaults(&d);
        CHECK(d.texture_panel_fix == 2 && d.texture_ground_shade == 1,
              "the pause-menu-only flat shade or the ground shading is not the default");
        ps2_settings_defaults(&ps2_cfg);
        ps2_cfg.texture_panel_fix = 0;
        ps2_cfg.texture_ground_shade = 0;
        ps2_settings_save();
        ps2_settings_defaults(&ps2_cfg);
        ps2_settings_load();
        CHECK(ps2_cfg.texture_panel_fix == 0 && ps2_cfg.texture_ground_shade == 0,
              "texture_panel_fix or texture_ground_shade did not survive a save and load");
        FILE *f = fopen(ps2_settings_path(), "w");
        fprintf(f, "[graphics]\ntexture_panel_fix = 5\ntexture_ground_shade = -3\n");
        fclose(f);
        ps2_settings_load();
        CHECK(ps2_cfg.texture_panel_fix == 2 && ps2_cfg.texture_ground_shade == 0,
              "texture options were not clamped (%d, %d)", ps2_cfg.texture_panel_fix,
              ps2_cfg.texture_ground_shade);
    }
    {
        const u32 obj = 0x003B3814u, opt = 0x003B3834u, mark = 0x003FFBE0u, byte = 0x003FFBC4u;
        ps2_cfg.game_169 = 0;
        ps2_cfg.game_169_declined = 0;
        ps2_w32(obj, 0x003E0000u);
        ps2_w32(opt, 0u);
        ps2_w32(mark, 0x003E46E8u);
        ps2_zero_aspect_field();
        CHECK(ps2_r32(opt) == 0 && ps2_r8(byte) == 0 && !ps2_zero_game_wide(), "off wrote the option");
        ps2_cfg.game_169 = 1;
        ps2_w32(obj, 0u);
        ps2_zero_aspect_field();
        CHECK(ps2_r32(opt) == 0, "wrote before the game built its options");
        ps2_w32(obj, 0x003E0000u);
        ps2_w32(opt, 7u);
        ps2_zero_aspect_field();
        CHECK(ps2_r32(opt) == 7, "overwrote an unexpected value");
        ps2_w32(opt, 0u);
        ps2_zero_aspect_field();
        CHECK(ps2_r32(opt) == 1 && ps2_r8(byte) == 1 && ps2_zero_game_wide(), "not set to 16:9");
        ps2_zero_aspect_menu_pick(1u);
        CHECK(!ps2_cfg.game_169_declined, "an unchanged value counted as a pick");
        ps2_zero_aspect_menu_pick(0u);       /* before the game stores it */
        CHECK(ps2_cfg.game_169_declined, "a pick of 4:3 was not remembered");
        ps2_w32(opt, 0u);
        ps2_zero_aspect_field();
        CHECK(ps2_r32(opt) == 0 && !ps2_zero_game_wide(), "overrode the pick of 4:3");
        ps2_zero_aspect_menu_pick(1u);
        CHECK(!ps2_cfg.game_169_declined, "picking 16:9 did not clear it");
        ps2_w32(mark, 0u);
        ps2_w8(byte, 0u);
        ps2_zero_aspect_field();
        CHECK(ps2_r32(opt) == 1 && ps2_r8(byte) == 0, "wrote the byte of an unbuilt object");
    }

    printf("settings test: %s\n", fails ? "FAILED" : "all checks passed");
    return fails ? 1 : 0;
}
