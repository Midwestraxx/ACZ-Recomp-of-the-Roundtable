/* What the Vulkan renderer's files share: ps2_video.c (the renderer proper),
 * ps2_vk_texstore.c (decoded textures), ps2_vk_texhd.c (replacement texture
 * uploads) and ps2_vk_ao.c (ambient occlusion).  Internal to the renderer;
 * the rest of the program uses ps2_vk.h. */
#ifndef PS2_VK_INTERNAL_H
#define PS2_VK_INTERNAL_H

#include "ps2_runtime.h"
#include "ps2_vk.h"
#include "ps2_texhd.h"
#include <vulkan/vulkan.h>

/* The decoded-texture store.  VK_TEX_BYTES bounds the host copies; GPU images
   come on top.  When it is full, textures not drawn for TEX_MIN_AGE fields give
   up their slot or their pixels (see ps2_vk_texture).  A slot that gave up its
   pixels keeps its GPU image for a later texture of the same size, so slots can
   outnumber the textures held.
   Keep it below 4 GB (u32 shift; the state dump writes the total as u32).
   The descriptor pool is sized from VK_MAX_TEXTURES; draw records hold the
   index in a u16 with 0xFFFF meaning none. */
#define VK_MAX_TEXTURES 32768
#define TEX_MIN_AGE     30u
#define VK_TEX_BYTES    (768u << 20)
_Static_assert(VK_MAX_TEXTURES < 0xFFFF, "texture index must fit vk_draw.tex");

typedef struct {
    u32 seq;
    u16 topology;
    u16 tex;
    u32 first, count;
    u32 frag_flags;
    u32 blend;
    u32 fix;
    u32 depth;
    float tex_w, tex_h;
    u32 fogcol;
    s32 scissor[4];
    u32 fb_w, fb_h;
    u16 rt;
    u16 tex_rt;
    u16 tex_depth;
    u16 tex_self;
    u16 date;
    u32 wrap;
    u16 minu, maxu, minv, maxv;
    u16 zrt;
    u16 emitter;
    u16 native;
    u16 npoint;
    float nbox[4];
    float nsun_z;
    u32 mvbase, mblock;
    u16 mcull;
    u32 movie;               /* ps2_movie.h tag, 0: no movie strip */
} vk_draw;

typedef struct {
    u64 key;
    u32 hash;
    u32 w, h;
    u8 *rgba;
    u8 *rgba_alt;
    u32 vram_base, vram_size;
    u32 generation;
    int uploaded_gen;
    u32 owner_gen;           /* generation at which the slot got this texture:
                              * an older upload shows the previous owner */
    u32 rec_seq;
    u32 levels;
    u32 hd;                  /* ps2_texhd reference of a larger replacement */
    VkImage image;
    VkDeviceMemory memory;
    VkImageView view;
    VkDescriptorSet set;
} vk_texture;

/* Larger replacement textures on the GPU.  ps2_texhd.c decides what is
 * resident; spare slots cover objects waiting for old frames to finish.  A
 * slot keeps its descriptor set and rewrites it when reused. */
#define HD_SLOTS (PS2_TEXHD_MAX_RESIDENT + 256u)

typedef struct {
    VkImage image;
    VkDeviceMemory memory;
    VkImageView view;
    VkDescriptorSet set;
    int busy;
} hd_gpu;

/* ps2_vk_texstore.c */
extern vk_texture textures[VK_MAX_TEXTURES];
extern u32 ntextures;
extern size_t tex_bytes;
extern int tex_want_mips;
extern u64 stat_tex_recycled, stat_tex_emptied, stat_tex_refused;
extern u64 stat_tex_bad_giveup, stat_tex_bad_draw;
int tex_check_on(void);
size_t tex_limit(void);
void tex_empty(u32 i);
int tex_stale(u32 ti);
VkDescriptorSet tex_set_of(u32 ti);
VkDescriptorSet tex_alt_set_of(u32 ti);

/* ps2_video.c, used by the texture store */
extern int vk_ready;
extern u32 tex_rec_seq;
void tex_check_giveup(u32 i);


#define FRAMES_IN_FLIGHT 3

#define RT_SLOTS 32
typedef struct {
    VkImage color, depth;
    VkDeviceMemory cmem, dmem;
    VkImageView cview, dview;
    VkDescriptorSet set;
    VkDescriptorSet dset;
    VkImage snap;
    VkDeviceMemory smem;
    VkImageView sview;
    VkDescriptorSet sset;
    VkImageLayout slayout;
    int snap_valid;
    int snap_ever;
    s32 sdx0, sdy0, sdx1, sdy1;
    int created;
    int drawn;
    int dclear;
    VkImage fimg;
    VkDeviceMemory fmem;
    VkImageView fview;
    VkDescriptorSet fset;
    VkImageLayout flayout;
    VkImageLayout layout;
    VkImageLayout dlayout;
} vk_target;

typedef struct {
    float map[4]; float bound[4]; float opts[4]; float grade[4];
    float deband[4];        /* threshold, radius, difference view, unused */
} present_push;

/* ps2_video.c, used by the texture uploads and the occlusion pass */
extern VkDevice dev;
extern VkSampler sampler_mip, sampler_hd_clamp;
extern vk_draw *rep_draws;
extern u32 rep_nverts, rep_ndraws;
u32 find_mem(u32 bits, VkMemoryPropertyFlags want);
int make_buffer(VkDeviceSize size, VkBufferUsageFlags usage,
                VkMemoryPropertyFlags props, VkBuffer *buf,
                VkDeviceMemory *mem, void **map);
void barrier_levels(VkCommandBuffer cmd, VkImage img, u32 base, u32 count,
                    VkImageLayout from, VkImageLayout to,
                    VkPipelineStageFlags2 srcStage, VkAccessFlags2 srcAccess,
                    VkPipelineStageFlags2 dstStage, VkAccessFlags2 dstAccess);
VkDescriptorSet alloc_set_s(VkImageView view, VkSampler smp);
void rebind_set_s(VkDescriptorSet set, VkImageView view, VkSampler smp);
int renderer_speed_enabled(void);

extern vk_target rts[RT_SLOTS];
extern u32 rt_w, rt_h, rt_scale;
extern u32 present_x, present_y, present_w, present_h;
extern VkPipelineLayout present_layout;
extern int rendering_open;
extern u64 stat_frames;
extern ps2_vk_vertex *rep_verts;
extern u32 depth_view_auto;
void barrier(VkCommandBuffer cmd, VkImage img, VkImageAspectFlags aspect,
             VkImageLayout from, VkImageLayout to,
             VkPipelineStageFlags2 srcStage, VkAccessFlags2 srcAccess,
             VkPipelineStageFlags2 dstStage, VkAccessFlags2 dstAccess);

/* ps2_vk_texhd.c */
void hd_pump(VkCommandBuffer cmd, u32 slot);
void vk_memory_watch(void);   /* ps2_video.c: HD texture limit from the system budget */


/* ps2_vk_movie.c */
void movie_pump(VkCommandBuffer cmd);
void movie_shift(const vk_draw *draws, u32 nd, ps2_vk_vertex *verts, u32 nv);
VkDescriptorSet movie_set_of(const vk_draw *d);
void movie_push(const vk_draw *d, float tex_size[2], float img_size[2], u32 *wrap);

/* ps2_vk_ao.c */
extern VkShaderModule ao_fs;
extern VkPipeline ao_pipe[2];     /* multiply into the scene, replace it */
extern int ao_fog_on;
int ao_mode(void);
u32 ao_find(u32 from, u32 to, u32 *color);
void ao_fog_sample(u32 end, u32 color, u32 depth);
void ao_pass(VkCommandBuffer cmd, vk_target *t, vk_target *zt);

#endif
