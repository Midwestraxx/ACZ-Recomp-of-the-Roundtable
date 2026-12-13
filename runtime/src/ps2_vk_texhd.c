/* Replacement-texture uploads (ps2_texhd.c decides what is resident; this file
 * puts it on the GPU).  Called from the renderer thread once per frame. */
#include "ps2_vk_internal.h"
#include "ps2_settings.h"
#include "ps2_texrep.h"
#include <SDL3/SDL_timer.h>
#include <string.h>

/* Limits for one frame's uploads after the first one, which may be any size
 * (a 2048x2048 file with its mips is 22 MB).  Each upload costs a memory
 * allocation, about half a millisecond here, so their number is limited too. */
#define HD_UPLOAD_PER_FRAME (24u << 20)
#define HD_UPLOADS_PER_FRAME 8u
#define HD_RETIRE_N         (HD_SLOTS + 512u)

static hd_gpu hd_objs[HD_SLOTS];
static struct { hd_gpu *obj; VkBuffer buf; VkDeviceMemory mem; u64 frame; }
    hd_retired[HD_RETIRE_N];
static u32 hd_nretired;
static u64 hd_frame;
/* One staging buffer for each frame in flight, made once and reused: making and
 * freeing one for every upload took up to 80 ms in a frame.  A file too large
 * for it gets a buffer of its own. */
static struct { VkBuffer buf; VkDeviceMemory mem; u8 *map; size_t used; }
    hd_staging[FRAMES_IN_FLIGHT];
/* The parts of one upload's time, for the slow-frame line (PS2_SPEED_LOG). */
static u64 hd_t_image, hd_t_staging, hd_t_copy;

static void hd_destroy(hd_gpu *g) {
    if (g->view) vkDestroyImageView(dev, g->view, NULL);
    if (g->image) vkDestroyImage(dev, g->image, NULL);
    if (g->memory) vkFreeMemory(dev, g->memory, NULL);
    g->view = VK_NULL_HANDLE;
    g->image = VK_NULL_HANDLE;
    g->memory = VK_NULL_HANDLE;
    g->busy = 0;
}

/* Called after this frame slot's fence: everything retired FRAMES_IN_FLIGHT
 * frames ago is no longer in use by the GPU. */
static void hd_collect(void) {
    u32 keep = 0;
    for (u32 i = 0; i < hd_nretired; i++) {
        if (hd_retired[i].frame + FRAMES_IN_FLIGHT > hd_frame) {
            hd_retired[keep++] = hd_retired[i];
            continue;
        }
        if (hd_retired[i].obj) hd_destroy(hd_retired[i].obj);
        if (hd_retired[i].buf) vkDestroyBuffer(dev, hd_retired[i].buf, NULL);
        if (hd_retired[i].mem) vkFreeMemory(dev, hd_retired[i].mem, NULL);
    }
    hd_nretired = keep;
}

static void hd_retire(hd_gpu *obj, VkBuffer buf, VkDeviceMemory mem) {
    if (hd_nretired >= HD_RETIRE_N) return;     /* leaked, never reached */
    hd_retired[hd_nretired].obj = obj;
    hd_retired[hd_nretired].buf = buf;
    hd_retired[hd_nretired].mem = mem;
    hd_retired[hd_nretired].frame = hd_frame;
    hd_nretired++;
}

static hd_gpu *hd_upload(VkCommandBuffer cmd, u32 slot,
                         const ps2_texhd_upload *u) {
    hd_gpu *g = NULL;
    VkBuffer buf = VK_NULL_HANDLE;
    VkDeviceMemory bmem = VK_NULL_HANDLE, mem = VK_NULL_HANDLE;
    VkImageCreateInfo ii;
    VkMemoryRequirements req;
    VkMemoryAllocateInfo ai;
    VkImageViewCreateInfo vi;
    VkBufferImageCopy regions[PS2_TEXHD_MAX_LEVELS];
    void *map = NULL;
    if (!u->levels || u->levels > PS2_TEXHD_MAX_LEVELS) return NULL;
    for (u32 i = 0; i < HD_SLOTS; i++)
        if (!hd_objs[i].busy) { g = &hd_objs[i]; break; }
    if (!g) return NULL;
    u64 t0 = SDL_GetTicksNS(), t1, t2;
    memset(&ii, 0, sizeof ii);
    ii.sType = VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO;
    ii.imageType = VK_IMAGE_TYPE_2D;
    ii.format = VK_FORMAT_R8G8B8A8_UNORM;
    ii.extent.width = u->w;
    ii.extent.height = u->h;
    ii.extent.depth = 1;
    ii.mipLevels = u->levels;
    ii.arrayLayers = 1;
    ii.samples = VK_SAMPLE_COUNT_1_BIT;
    ii.tiling = VK_IMAGE_TILING_OPTIMAL;
    ii.usage = VK_IMAGE_USAGE_SAMPLED_BIT | VK_IMAGE_USAGE_TRANSFER_DST_BIT;
    ii.sharingMode = VK_SHARING_MODE_EXCLUSIVE;
    ii.initialLayout = VK_IMAGE_LAYOUT_UNDEFINED;
    if (vkCreateImage(dev, &ii, NULL, &g->image) != VK_SUCCESS) {
        g->image = VK_NULL_HANDLE;
        return NULL;
    }
    vkGetImageMemoryRequirements(dev, g->image, &req);
    memset(&ai, 0, sizeof ai);
    ai.sType = VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO;
    ai.allocationSize = req.size;
    ai.memoryTypeIndex = find_mem(req.memoryTypeBits,
                                  VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT);
    if (vkAllocateMemory(dev, &ai, NULL, &mem) != VK_SUCCESS) goto fail;
    g->memory = mem;
    if (vkBindImageMemory(dev, g->image, g->memory, 0) != VK_SUCCESS) goto fail;
    memset(&vi, 0, sizeof vi);
    vi.sType = VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO;
    vi.image = g->image;
    vi.viewType = VK_IMAGE_VIEW_TYPE_2D;
    vi.format = VK_FORMAT_R8G8B8A8_UNORM;
    vi.subresourceRange.aspectMask = VK_IMAGE_ASPECT_COLOR_BIT;
    vi.subresourceRange.levelCount = u->levels;
    vi.subresourceRange.layerCount = 1;
    if (vkCreateImageView(dev, &vi, NULL, &g->view) != VK_SUCCESS) {
        g->view = VK_NULL_HANDLE;
        goto fail;
    }
    {   VkSampler smp = (u->flags & PS2_TEXHD_CLAMP) ? sampler_hd_clamp
                                                     : sampler_mip;
        if (g->set) rebind_set_s(g->set, g->view, smp);
        else g->set = alloc_set_s(g->view, smp);
    }
    if (!g->set) goto fail;
    t1 = SDL_GetTicksNS();
    hd_t_image += t1 - t0;
    size_t base = 0;
    VkBuffer src;
    if (!hd_staging[slot].map && u->bytes <= HD_UPLOAD_PER_FRAME) {
        void *m = NULL;
        if (make_buffer(HD_UPLOAD_PER_FRAME, VK_BUFFER_USAGE_TRANSFER_SRC_BIT,
                        VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT
                            | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT,
                        &hd_staging[slot].buf, &hd_staging[slot].mem, &m) == 0)
            hd_staging[slot].map = (u8 *)m;
    }
    if (hd_staging[slot].map
        && u->bytes <= HD_UPLOAD_PER_FRAME - hd_staging[slot].used) {
        base = hd_staging[slot].used;
        hd_staging[slot].used += (u->bytes + 255u) & ~(size_t)255u;
        if (hd_staging[slot].used > HD_UPLOAD_PER_FRAME)
            hd_staging[slot].used = HD_UPLOAD_PER_FRAME;
        src = hd_staging[slot].buf;
        map = hd_staging[slot].map + base;
    } else {
        if (make_buffer(u->bytes, VK_BUFFER_USAGE_TRANSFER_SRC_BIT,
                        VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT
                            | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT,
                        &buf, &bmem, &map) != 0)
            goto fail;
        src = buf;
    }
    t2 = SDL_GetTicksNS();
    hd_t_staging += t2 - t1;
    memcpy(map, u->pixels, u->bytes);
    hd_t_copy += SDL_GetTicksNS() - t2;
    {
        size_t at = 0;
        u32 w = u->w, h = u->h;
        memset(regions, 0, sizeof regions);
        for (u32 l = 0; l < u->levels; l++) {
            regions[l].bufferOffset = base + at;
            regions[l].imageSubresource.aspectMask = VK_IMAGE_ASPECT_COLOR_BIT;
            regions[l].imageSubresource.mipLevel = l;
            regions[l].imageSubresource.layerCount = 1;
            regions[l].imageExtent.width = w;
            regions[l].imageExtent.height = h;
            regions[l].imageExtent.depth = 1;
            at += (size_t)w * h * 4u;
            w = w > 1u ? w / 2u : 1u;
            h = h > 1u ? h / 2u : 1u;
        }
    }
    barrier_levels(cmd, g->image, 0, u->levels,
                   VK_IMAGE_LAYOUT_UNDEFINED, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL,
                   VK_PIPELINE_STAGE_2_TOP_OF_PIPE_BIT, 0,
                   VK_PIPELINE_STAGE_2_TRANSFER_BIT, VK_ACCESS_2_TRANSFER_WRITE_BIT);
    vkCmdCopyBufferToImage(cmd, src, g->image, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL,
                           u->levels, regions);
    barrier_levels(cmd, g->image, 0, u->levels,
                   VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL,
                   VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL,
                   VK_PIPELINE_STAGE_2_TRANSFER_BIT, VK_ACCESS_2_TRANSFER_WRITE_BIT,
                   VK_PIPELINE_STAGE_2_FRAGMENT_SHADER_BIT, VK_ACCESS_2_SHADER_READ_BIT);
    if (buf) hd_retire(NULL, buf, bmem);
    g->busy = 1;
    return g;
fail:
    if (buf) vkDestroyBuffer(dev, buf, NULL);
    if (bmem) vkFreeMemory(dev, bmem, NULL);
    hd_destroy(g);
    return NULL;
}

/* Time the render thread spends on replacements, for the report. */
static u64 hd_pump_ns, hd_pump_max_ns;
static u32 hd_pump_slow;                    /* frames over 4 ms */
/* Once per frame, outside any render pass and before the draws: note what the
 * frame draws, drop what the budget evicted, upload what is ready. */
void hd_pump(VkCommandBuffer cmd, u32 slot) {
    ps2_texhd_upload u;
    size_t spent = 0;
    void *old;
    u64 began = SDL_GetTicksNS();
    hd_frame++;
    hd_collect();
    hd_staging[slot].used = 0;     /* this slot's fence has been waited for */
    u64 collected = SDL_GetTicksNS(), used;
    u32 uploads = 0;
    size_t uploaded = 0;
    hd_t_image = hd_t_staging = hd_t_copy = 0;
    /* About every ten seconds, when speed is being logged: writing it takes
     * time in the frame. */
    if (!(hd_frame % 600u) && renderer_speed_enabled()) {
        ps2_texrep_status rep;
        ps2_texhd_report();
        ps2_texrep_get_status(&rep);
        ps2_log("texhd: render thread work %.2f ms a frame on average, %.1f ms "
                "worst, %u frames over 4 ms", (double)hd_pump_ns / 1e6 / (double)hd_frame,
                (double)hd_pump_max_ns / 1e6, hd_pump_slow);
        if (rep.terrain_files)
            ps2_log("texrep: %u different ground tiles of the terrain pack drawn; "
                    "%u of %u ground windows looked up were found",
                    rep.terrain_matched, rep.terrain_hits, rep.terrain_lookups);
        ps2_gs_ground_report();
    }
    vk_memory_watch();
    ps2_texhd_new_frame();
    if (ps2_cfg.texture_replacements)
        for (u32 i = 0; i < rep_ndraws; i++) {
            u16 ti = rep_draws[i].tex;
            if (ti == 0xFFFF || ti >= ntextures) continue;
            u32 ref = __atomic_load_n(&textures[ti].hd, __ATOMIC_ACQUIRE);
            if (ref) {
                ps2_texhd_use(ref);
                u32 alt = ps2_texhd_alt(ref);
                if (alt) ps2_texhd_use(alt);
            }
        }
    used = SDL_GetTicksNS();
    while ((old = ps2_texhd_next_evicted()) != NULL)
        hd_retire((hd_gpu *)old, VK_NULL_HANDLE, VK_NULL_HANDLE);
    while (spent < HD_UPLOAD_PER_FRAME && uploads < HD_UPLOADS_PER_FRAME
           && ps2_texhd_next_upload(&u, spent ? HD_UPLOAD_PER_FRAME - spent : 0)) {
        size_t bytes = u.bytes;
        ps2_texhd_upload_done(&u, hd_upload(cmd, slot, &u));
        spent += bytes;
        uploads++;
        uploaded += bytes;
    }
    u64 took = SDL_GetTicksNS() - began;
    hd_pump_ns += took;
    if (took > hd_pump_max_ns) hd_pump_max_ns = took;
    if (took > 4000000u) hd_pump_slow++;
    if (took > 15000000u && renderer_speed_enabled()) {
        static u32 said;
        if (said++ < 60)
            ps2_log("texhd: slow frame %llu: %.1f ms = freeing old %.1f, report and "
                    "draw list %.1f, %u uploads (%.1f MB): image memory %.1f, "
                    "staging memory %.1f, copy %.1f",
                    (unsigned long long)hd_frame, (double)took / 1e6,
                    (double)(collected - began) / 1e6,
                    (double)(used - collected) / 1e6, uploads,
                    (double)uploaded / 1048576.0, (double)hd_t_image / 1e6,
                    (double)hd_t_staging / 1e6, (double)hd_t_copy / 1e6);
    }
}
