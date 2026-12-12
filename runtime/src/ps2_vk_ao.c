/* Ambient occlusion: darkens creases in the scene using its depth buffer
 * (shaders/ao.frag), with the game's distance fog sampled for it.  The
 * pipelines are made with the others in ps2_video.c's vk_init. */
#include "ps2_vk_internal.h"
#include "ps2_settings.h"
#include "ps2_diag.h"
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* Experimental ambient occlusion (shaders/ao.frag).  F5 cycles; PS2_AO=1|2.
 * Tuning: PS2_AO_RADIUS (native pixels), PS2_AO_STRENGTH, PS2_AO_BIAS,
 * PS2_AO_DARK (most darkening, 0..1), PS2_AO_FADE_FAR, PS2_AO_FADE_NEAR,
 * PS2_AO_FOG (fog factor for full strength, 0 ignores the game's fog; AC Zero),
 * PS2_AO_FOG_LOG=N (log the sampled fog curve every Nth pass),
 * PS2_AO_HALO_FIX=1 (reject one-sided depth steps).
 * Test aid PS2_AO_COMPARE, both from the same frame: 1 = occlusion alone, red
 * old, green halo fix, blue old with fog factor 1.0; 2 = normal picture, old
 * left of the middle, halo fix right of it. */
enum { AO_OFF, AO_ON, AO_ONLY, AO_MODES };
VkShaderModule ao_fs;
VkPipeline ao_pipe[2];         /* multiply into the scene, replace it */

int ao_mode(void) {
    return ps2_diag_ao(ps2_cfg.ao);
}

static int ao_flag(const char *name) {
#if PS2_DIAG
    const char *e = getenv(name);
    return e ? atoi(e) : 0;
#else
    (void)name; return 0;
#endif
}

static float ao_env(const char *name, float dflt) {
#if PS2_DIAG
    const char *e = getenv(name);
    return e ? (float)atof(e) : dflt;
#else
    (void)name; return dflt;
#endif
}

/* Distance fog for the AO pass.  AC Zero hazes its terrain
 * with the GS's per-vertex fog (1 = none, 0 = only fog colour), which is mixed
 * in by the same draws that write the depth, so the AO pass runs on top of it.
 * Each frame the fog is sampled from those draws' vertices as a curve over
 * depth, so it follows whatever the current mission sets.  The knots are evenly
 * spaced in log2(depth); ao.frag uses the same spacing. */
#define AO_FOG_KNOTS 16
#define AO_FOG_LOG_FAR  (-17.0f)         /* log2(depth) of the first knot */
#define AO_FOG_LOG_NEAR (-7.0f)          /* and of the last */
#define AO_FOG_MIN_VERTS 600u            /* fewer: treat the scene as fog-free */

static u8 ao_fog_curve[AO_FOG_KNOTS];    /* fog factor, 0..255, far to near */
int ao_fog_on;

#if PS2_GAME_ACZERO
/* Looks at the scene draws before `end`: depth-tested, depth-writing geometry
 * on the occluded colour and depth targets. */
void ao_fog_sample(u32 end, u32 color, u32 depth) {
    float sum[AO_FOG_KNOTS] = { 0 }, weight[AO_FOG_KNOTS] = { 0 };
    u32 verts = 0;
    ao_fog_on = 0;
    for (u32 i = 0; i < end && i < rep_ndraws; i++) {
        const vk_draw *d = &rep_draws[i];
        u32 z = d->zrt < RT_SLOTS ? d->zrt : d->rt;
        if (z != depth || d->rt != color || d->native == PS2_VK_NATIVE_MESH
            || !((d->depth >> 2) & 1u) || (d->depth & 3u) < 2u
            || !((d->frag_flags >> 16) & 1u))   /* GS fog enabled */
            continue;
        for (u32 k = 0; k < d->count; k++) {
            const ps2_vk_vertex *v = &rep_verts[d->first + k];
            if (!(v->z > 0.0f)) continue;
            float x = (log2f(v->z) - AO_FOG_LOG_FAR)
                      * ((AO_FOG_KNOTS - 1) / (AO_FOG_LOG_NEAR - AO_FOG_LOG_FAR));
            if (x < 0.0f) x = 0.0f;
            if (x > AO_FOG_KNOTS - 1) x = AO_FOG_KNOTS - 1;
            int a = (int)x;
            if (a > AO_FOG_KNOTS - 2) a = AO_FOG_KNOTS - 2;
            float t = x - (float)a;
            float fog = v->fog < 0.0f ? 0.0f : v->fog > 1.0f ? 1.0f : v->fog;
            sum[a] += (1.0f - t) * fog;
            weight[a] += 1.0f - t;
            sum[a + 1] += t * fog;
            weight[a + 1] += t;
            verts++;
        }
    }
    if (verts < AO_FOG_MIN_VERTS) return;
    /* Fog can only grow with distance: pool neighbouring knots that say
     * otherwise (weighted, so a few odd vertices cannot bend the curve). */
    float val[AO_FOG_KNOTS], wt[AO_FOG_KNOTS];
    int first[AO_FOG_KNOTS], n = 0;
    for (int i = 0; i < AO_FOG_KNOTS; i++) {
        if (weight[i] < 4.0f) continue;      /* too little to say anything */
        val[n] = sum[i] / weight[i];
        wt[n] = weight[i];
        first[n++] = i;
        while (n > 1 && val[n - 2] > val[n - 1]) {
            val[n - 2] = (val[n - 2] * wt[n - 2] + val[n - 1] * wt[n - 1])
                         / (wt[n - 2] + wt[n - 1]);
            wt[n - 2] += wt[n - 1];
            n--;
        }
    }
    if (!n) return;
    /* Fill every knot: pooled value where sampled, straight lines across gaps,
     * and the end values held beyond the sampled depths. */
    float knot[AO_FOG_KNOTS];
    int block = 0, last = -1;
    for (int i = 0; i < AO_FOG_KNOTS; i++) {
        if (weight[i] < 4.0f) continue;
        while (block + 1 < n && i >= first[block + 1]) block++;
        knot[i] = val[block];
        if (last < 0)
            for (int j = 0; j < i; j++) knot[j] = knot[i];
        else
            for (int j = last + 1; j < i; j++)
                knot[j] = knot[last] + (knot[i] - knot[last])
                          * (float)(j - last) / (float)(i - last);
        last = i;
    }
    for (int j = last + 1; j < AO_FOG_KNOTS; j++) knot[j] = knot[last];
    for (int i = 0; i < AO_FOG_KNOTS; i++)
        ao_fog_curve[i] = (u8)(knot[i] * 255.0f + 0.5f);
    ao_fog_on = 1;
    static int log_every = -1, calls;
    if (log_every < 0) {
        const char *e = PS2_DEVENV("PS2_AO_FOG_LOG");
        log_every = e ? atoi(e) : 0;
    }
    if (log_every > 0 && calls++ % log_every == 0) {
        char line[AO_FOG_KNOTS * 4 + 1];
        for (int i = 0; i < AO_FOG_KNOTS; i++)
            snprintf(line + 4 * i, 5, " %3u", ao_fog_curve[i]);
        ps2_log("ao-fog: field %llu, %u fogged vertices, far to near:%s",
                (unsigned long long)stat_frames, verts, line);
    }
}
#endif

/* Darken creases in `t` using the depth in `zt`.  Uses its own rendering; the
 * caller must forget whatever it had bound. */
void ao_pass(VkCommandBuffer cmd, vk_target *t, vk_target *zt) {
    VkRenderingAttachmentInfo col;
    VkRenderingInfo ri;
    VkViewport vp;
    VkRect2D sc;
    present_push pp;
    static int compare = -1;
    const int halo_fix = ps2_trial(PS2_X_AOHALO);
    if (compare < 0) compare = ao_flag("PS2_AO_COMPARE");
    int m = ao_mode() == AO_ONLY || compare == 1;
    /* t and zt are often the same slot: only its colour is attached here. */
    if (!ao_pipe[m]
        || t->layout != VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL
        || zt->dlayout == VK_IMAGE_LAYOUT_UNDEFINED) return;
    if (rendering_open) { vkCmdEndRendering(cmd); rendering_open = 0; }
    if (zt->dlayout != VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL) {
        barrier(cmd, zt->depth, VK_IMAGE_ASPECT_DEPTH_BIT, zt->dlayout,
                VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL,
                VK_PIPELINE_STAGE_2_EARLY_FRAGMENT_TESTS_BIT
                | VK_PIPELINE_STAGE_2_LATE_FRAGMENT_TESTS_BIT,
                VK_ACCESS_2_DEPTH_STENCIL_ATTACHMENT_WRITE_BIT,
                VK_PIPELINE_STAGE_2_FRAGMENT_SHADER_BIT,
                VK_ACCESS_2_SHADER_READ_BIT);
        zt->dlayout = VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL;
    }
    barrier(cmd, t->color, VK_IMAGE_ASPECT_COLOR_BIT,
            VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL,
            VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL,
            VK_PIPELINE_STAGE_2_COLOR_ATTACHMENT_OUTPUT_BIT,
            VK_ACCESS_2_COLOR_ATTACHMENT_WRITE_BIT,
            VK_PIPELINE_STAGE_2_COLOR_ATTACHMENT_OUTPUT_BIT,
            VK_ACCESS_2_COLOR_ATTACHMENT_READ_BIT
            | VK_ACCESS_2_COLOR_ATTACHMENT_WRITE_BIT);
    memset(&col, 0, sizeof col);
    col.sType = VK_STRUCTURE_TYPE_RENDERING_ATTACHMENT_INFO;
    col.imageView = t->cview;
    col.imageLayout = VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL;
    col.loadOp = VK_ATTACHMENT_LOAD_OP_LOAD;
    col.storeOp = VK_ATTACHMENT_STORE_OP_STORE;
    memset(&ri, 0, sizeof ri);
    ri.sType = VK_STRUCTURE_TYPE_RENDERING_INFO;
    ri.renderArea.extent.width = rt_w * rt_scale;
    ri.renderArea.extent.height = rt_h * rt_scale;
    ri.layerCount = 1;
    ri.colorAttachmentCount = 1;
    ri.pColorAttachments = &col;
    vkCmdBeginRendering(cmd, &ri);
    vp.x = vp.y = 0.0f;
    vp.width = (float)(rt_w * rt_scale);
    vp.height = (float)(rt_h * rt_scale);
    vp.minDepth = 0.0f;
    vp.maxDepth = 1.0f;
    vkCmdSetViewport(cmd, 0, 1, &vp);
    /* Only the part that is displayed. */
    u32 w = (present_w ? present_w : rt_w) * rt_scale;
    u32 h = (present_h ? present_h : rt_h) * rt_scale;
    sc.offset.x = (s32)(present_x * rt_scale);
    sc.offset.y = (s32)(present_y * rt_scale);
    if ((u32)sc.offset.x + w > rt_w * rt_scale) w = rt_w * rt_scale - (u32)sc.offset.x;
    if ((u32)sc.offset.y + h > rt_h * rt_scale) h = rt_h * rt_scale - (u32)sc.offset.y;
    sc.extent.width = w;
    sc.extent.height = h;
    vkCmdSetScissor(cmd, 0, 1, &sc);
    memset(&pp, 0, sizeof pp);
    pp.map[0] = (float)sc.offset.x;
    pp.map[1] = (float)sc.offset.y;
    pp.map[2] = (float)w;
    pp.map[3] = (float)h;
    pp.bound[0] = ao_env("PS2_AO_RADIUS", 8.0f) * (float)rt_scale;
    pp.bound[1] = ao_env("PS2_AO_STRENGTH", 65.0f);
    pp.bound[2] = 0.25f;
    if (halo_fix) pp.bound[2] = -pp.bound[2];   /* the shader's flag for it */
    pp.deband[0] = (float)compare;              /* ao.frag's "test" */
    pp.bound[3] = ao_env("PS2_AO_BIAS", 0.004f);
    /* The fade depths come from what AC Zero's Mission 03 draws: terrain from
     * about 2e-5 at the horizon to 4e-4 close by. */
    pp.opts[1] = ao_env("PS2_AO_FADE_FAR", 2.5e-5f);
    pp.opts[2] = ao_env("PS2_AO_FADE_NEAR", 1.0e-4f);
    pp.opts[3] = ao_env("PS2_AO_DARK", ps2_cfg.ao_strength);
    /* Fog factor at which the occlusion is back to full strength; 0 (the
     * shader's "no fog data") ignores the game's fog.  grade[] carries the
     * curve as 16 bytes, read as a uvec4. */
    if (ao_fog_on) {
        pp.opts[0] = ao_env("PS2_AO_FOG", 0.7f);
        memcpy(pp.grade, ao_fog_curve, sizeof ao_fog_curve);
    }
    vkCmdBindPipeline(cmd, VK_PIPELINE_BIND_POINT_GRAPHICS, ao_pipe[m]);
    vkCmdBindDescriptorSets(cmd, VK_PIPELINE_BIND_POINT_GRAPHICS,
                            present_layout, 0, 1, &zt->dset, 0, NULL);
    vkCmdPushConstants(cmd, present_layout, VK_SHADER_STAGE_FRAGMENT_BIT,
                       0, sizeof pp, &pp);
    vkCmdDraw(cmd, 3, 1, 0, 0);
    vkCmdEndRendering(cmd);
    static int said;
    if (!said) {
        said = 1;
        ps2_log("ao: first pass, %ux%u at %d,%d, depth layout %d", w, h,
                sc.offset.x, sc.offset.y, (int)zt->dlayout);
    }
}

/* The last draw of scene geometry in [from, to): occlusion goes after it.
 * Returns the index to apply it before, or ~0u for a field with little
 * geometry. */
u32 ao_find(u32 from, u32 to, u32 *color) {
    u64 verts = 0;
    u32 at = ~0u, i;
    for (i = from; i < to; i++) {
        const vk_draw *v = &rep_draws[i];
        u32 z = v->zrt < RT_SLOTS ? v->zrt : v->rt;
        if (z == depth_view_auto && v->rt < RT_SLOTS
            && ((v->depth >> 2) & 1u) && (v->depth & 3u) >= 2u) {
            verts += v->count;
            at = i + 1;
            *color = v->rt;
        }
    }
    return verts > 3000 ? at : ~0u;
}
