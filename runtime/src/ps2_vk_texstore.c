/* The decoded-texture store: the game's textures as RGBA on the host, with
 * their slots in the GPU's texture table (see the note in ps2_vk_internal.h).
 * No Vulkan calls here; tools/texstore_test.c links this file as it is. */
#include "ps2_vk_internal.h"
#include "ps2_diag.h"
#include "ps2_settings.h"
#include "ps2_texdump.h"
#include "ps2_texhd.h"
#include <stdlib.h>
#include <string.h>

vk_texture textures[VK_MAX_TEXTURES];
u32 ntextures;


#define TEX_HASH 4096u
static s32 tex_head[TEX_HASH], tex_tail[TEX_HASH], tex_next[VK_MAX_TEXTURES];
static int tex_index_ready;

static u32 tex_bucket(u64 key) { return (u32)((key * 0x9E3779B97F4A7C15ull) >> 52); }

static s32 tex_first(u64 key) {
    if (!tex_index_ready) return -1;
    return tex_head[tex_bucket(key)];
}

static void tex_index_add(u32 i) {
    u32 b;
    if (!tex_index_ready) {
        for (u32 k = 0; k < TEX_HASH; k++) tex_head[k] = tex_tail[k] = -1;
        tex_index_ready = 1;
    }
    b = tex_bucket(textures[i].key);
    tex_next[i] = -1;
    if (tex_tail[b] >= 0) tex_next[tex_tail[b]] = (s32)i;
    else tex_head[b] = (s32)i;
    tex_tail[b] = (s32)i;
}

static void tex_index_remove(u32 i) {
    u32 b = tex_bucket(textures[i].key);
    s32 prev = -1;
    for (s32 c = tex_head[b]; c >= 0; prev = c, c = tex_next[c]) {
        if (c != (s32)i) continue;
        if (prev >= 0) tex_next[prev] = tex_next[c];
        else tex_head[b] = tex_next[c];
        if (tex_tail[b] == c) tex_tail[b] = prev;
        tex_next[c] = -1;
        return;
    }
}
size_t tex_bytes;
int tex_want_mips;          /* the texture being added will be mipped */
u64 stat_tex_recycled, stat_tex_emptied, stat_tex_refused;
/* PS2_TEX_STORE_CHECK=1 counts broken promises: a slot given up while a list not
 * yet replaced still draws it, and a draw recorded with an emptied slot. */
u64 stat_tex_bad_giveup, stat_tex_bad_draw;
int tex_check_on(void) {
    static int on = -1;
    if (on < 0) on = PS2_DEVENV("PS2_TEX_STORE_CHECK") != NULL;
    return on;
}
int tex_stale(u32 ti) {
    return (s32)((u32)textures[ti].uploaded_gen - textures[ti].owner_gen) < 0;
}

/* The set a draw samples: the larger replacement once it is on the GPU, else
 * the game's own pixels. */
VkDescriptorSet tex_set_of(u32 ti) {
    u32 ref = __atomic_load_n(&textures[ti].hd, __ATOMIC_ACQUIRE);
    if (ref && ps2_cfg.texture_replacements && !ps2_diag_hd_off()) {
        const hd_gpu *g = (const hd_gpu *)ps2_texhd_gpu(ref);
        if (g) return g->set;
    }
    /* A re-owned slot not uploaded yet (staging full): draw white, not the
     * previous owner's picture. */
    if (tex_stale(ti)) return VK_NULL_HANDLE;
    return textures[ti].set;
}
/* The set of the slot's second replacement (ps2_texhd_set_alt) once it is on
 * the GPU, else VK_NULL_HANDLE. */
VkDescriptorSet tex_alt_set_of(u32 ti) {
    u32 ref = __atomic_load_n(&textures[ti].hd, __ATOMIC_ACQUIRE);
    if (!ref || !ps2_cfg.texture_replacements || ps2_diag_hd_off()) return VK_NULL_HANDLE;
    u32 alt = ps2_texhd_alt(ref);
    const hd_gpu *g = alt ? (const hd_gpu *)ps2_texhd_gpu(alt) : NULL;
    return g ? g->set : VK_NULL_HANDLE;
}
u32 ps2_vk_texture_native(u32 src, u32 x, u32 y, u32 w, u32 h) {
    static u8 *buf;
    static size_t cap;
    vk_texture *s;
    const u8 *px;
    u64 key;
    u32 hash, idx, levels = 1;
    if (!vk_ready || src >= ntextures) return 0xFFFFFFFFu;
    s = &textures[src];
    px = __atomic_load_n(&s->rgba, __ATOMIC_ACQUIRE);
    if (!px || s->levels > 1u || x >= s->w || y >= s->h) return 0xFFFFFFFFu;
    if (w > s->w - x) w = s->w - x;
    if (h > s->h - y) h = s->h - y;
    if (!w || !h) return 0xFFFFFFFFu;
    key = (1ull << 63) | ((s->key * 0x9E3779B97F4A7C15ull) >> 1);
    key ^= ((u64)x << 42) ^ ((u64)y << 30) ^ ((u64)w << 16) ^ (u64)h;
    key |= 1ull << 63;
    hash = (s->hash * 16777619u) ^ (x * 73856093u) ^ (y * 19349663u)
         ^ (w * 83492791u) ^ h;
    for (s32 i = tex_first(key); i >= 0; i = tex_next[i])
        if (textures[i].key == key && textures[i].hash == hash
            && textures[i].w == w && textures[i].h == h) {
            textures[i].rec_seq = tex_rec_seq;
            return (u32)i;
        }
    if ((size_t)w * h * 4u > cap) {
        u8 *n = (u8 *)realloc(buf, (size_t)w * h * 4u);
        if (!n) return 0xFFFFFFFFu;
        buf = n;
        cap = (size_t)w * h * 4u;
    }
    for (u32 r = 0; r < h; r++)
        memcpy(buf + (size_t)r * w * 4u, px + ((size_t)(y + r) * s->w + x) * 4u,
               (size_t)w * 4u);
    tex_want_mips = 1;
    idx = ps2_vk_texture(key, hash, buf, w, h);
    tex_want_mips = 0;
    if (idx == 0xFFFFFFFFu) return idx;
    while ((w >> levels) || (h >> levels)) levels++;
    if (!textures[idx].image) textures[idx].levels = levels;
    return textures[idx].levels > 1u ? idx : 0xFFFFFFFFu;
}

u32 ps2_vk_texture_native_find(u64 key, u32 hash, u32 w, u32 h) {
    if (!vk_ready || !w || !h) return 0xFFFFFFFFu;
    key |= 1ull << 63;
    for (s32 i = tex_first(key); i >= 0; i = tex_next[i])
        if (textures[i].key == key && textures[i].hash == hash
            && textures[i].w == w && textures[i].h == h) {
            textures[i].rec_seq = tex_rec_seq;
            return (u32)i;
        }
    return 0xFFFFFFFFu;
}

u32 ps2_vk_texture_native_rgba(u64 key, u32 hash, const u8 *rgba, u32 w, u32 h) {
    u32 idx, levels = 1;
    if (!vk_ready || !w || !h) return 0xFFFFFFFFu;
    idx = ps2_vk_texture_native_find(key, hash, w, h);
    if (idx != 0xFFFFFFFFu) return idx;
    key |= 1ull << 63;
    tex_want_mips = 1;
    idx = ps2_vk_texture(key, hash, rgba, w, h);
    tex_want_mips = 0;
    if (idx == 0xFFFFFFFFu) return idx;
    while ((w >> levels) || (h >> levels)) levels++;
    if (!textures[idx].image) textures[idx].levels = levels;
    return textures[idx].levels > 1u ? idx : 0xFFFFFFFFu;
}

u32 ps2_vk_texture_find(u64 key, u32 hash, u32 w, u32 h) {
    if (!vk_ready) return 0xFFFFFFFFu;
    for (s32 i = tex_first(key); i >= 0; i = tex_next[i])
        if (textures[i].key == key && textures[i].hash == hash
            && textures[i].w == w && textures[i].h == h) {
            textures[i].rec_seq = tex_rec_seq;
            return (u32)i;
        }
    return 0xFFFFFFFFu;
}

/* Callers that kept an index ask this before drawing with it.  A yes counts as a
 * use, so the entry is not given away between the answer and the draw. */
int ps2_vk_texture_is(u32 idx, u64 key, u32 hash) {
    if (idx >= ntextures || !textures[idx].rgba || textures[idx].key != key
        || textures[idx].hash != hash)
        return 0;
    textures[idx].rec_seq = tex_rec_seq;
    return 1;
}

const u8 *ps2_vk_texture_pixels(u32 idx) {
    return idx < ntextures ? __atomic_load_n(&textures[idx].rgba, __ATOMIC_ACQUIRE) : NULL;
}

void ps2_vk_texture_size(u32 idx, u32 *w, u32 *h) {
    *w = idx < ntextures ? textures[idx].w : 0u;
    *h = idx < ntextures ? textures[idx].h : 0u;
}

size_t tex_limit(void) {
    static size_t limit;
    if (!limit) {                  /* PS2_TEX_STORE_MB: a small store, for tests */
        const char *e = getenv("PS2_TEX_STORE_MB");
        long mb = e ? strtol(e, NULL, 0) : 0;
        limit = mb > 0 && mb < 4000 ? (size_t)mb << 20 : (size_t)VK_TEX_BYTES;
    }
    return limit;
}

/* Fields taken by the renderer since the texture was last used: tex_rec_seq does
 * not advance while a list is still waiting to be drawn. */
static u32 tex_age(u32 i) { return tex_rec_seq - textures[i].rec_seq; }

static u32 tex_min_age(void) {
    static int age = -1;
    if (age < 0) {                 /* PS2_TEX_STORE_AGE=0: no protection, to
                                    * show that the check catches it */
        const char *e = PS2_DEVENV("PS2_TEX_STORE_AGE");
        age = e ? (int)strtol(e, NULL, 0) : (int)TEX_MIN_AGE;
    }
    return (u32)age;
}

/* Drops a texture's pixels.  The slot keeps its GPU image and descriptor set. */
void tex_empty(u32 i) {
    vk_texture *t = &textures[i];
    size_t bytes = (size_t)t->w * t->h * 4u;
    tex_check_giveup(i);
    tex_index_remove(i);
    tex_bytes -= bytes * (t->rgba_alt ? 2u : 1u);
    free(t->rgba_alt);
    t->rgba_alt = NULL;
    {   u8 *old = t->rgba;
        __atomic_store_n(&t->rgba, (u8 *)NULL, __ATOMIC_RELEASE);
        free(old);
    }
    __atomic_store_n(&t->hd, 0u, __ATOMIC_RELEASE);
    t->key = 0;
    t->hash = 0;
}

static int tex_older(const void *a, const void *b) {
    u32 x = tex_age(*(const u32 *)a), y = tex_age(*(const u32 *)b);
    return x < y ? 1 : x > y ? -1 : 0;
}

/* Empties the longest-unused textures until `need` more bytes fit with an eighth
 * of the store to spare, so that this does not run for every new texture. */
static void tex_trim(size_t need) {
    static u32 order[VK_MAX_TEXTURES];
    size_t target = tex_limit() - tex_limit() / 8u;
    u32 n = 0;
    for (u32 i = 0; i < ntextures; i++)
        if (textures[i].rgba && tex_age(i) > tex_min_age()) order[n++] = i;
    qsort(order, n, sizeof order[0], tex_older);
    for (u32 k = 0; k < n && tex_bytes + need > target; k++) {
        tex_empty(order[k]);
        stat_tex_emptied++;
    }
}

/* Slots a new w x h texture could take over, with a fitting GPU image: `old` is
 * the longest-unused one that still holds pixels, `hollow` one already emptied. */
static void tex_candidates(u32 w, u32 h, u32 *old, u32 *hollow) {
    u32 oldest = tex_min_age(), found = 0;
    *old = *hollow = 0xFFFFFFFFu;
    for (u32 i = 0; i < ntextures; i++) {
        const vk_texture *t = &textures[i];
        if (t->w != w || t->h != h || (t->levels > 1u) != tex_want_mips) continue;
        if (!t->rgba) {
            *hollow = i;
        } else if (tex_age(i) > oldest || (!found && !tex_min_age())) {
            found = 1;
            oldest = tex_age(i);
            *old = i;
        }
    }
}

u32 ps2_vk_texture(u64 key, u32 hash, const u8 *rgba, u32 w, u32 h) {
    size_t bytes = (size_t)w * h * 4u;
    u32 i, spare = 0xFFFFFFFFu, old, hollow;
    if (!vk_ready || !w || !h) return 0xFFFFFFFFu;
    ps2_texdump_offer(key, hash, rgba, w, h);
    for (s32 c = tex_first(key); c >= 0; c = tex_next[c]) {
        i = (u32)c;
        if (textures[i].key != key || textures[i].w != w || textures[i].h != h)
            continue;
        if (textures[i].hash == hash) {
            textures[i].rec_seq = tex_rec_seq;
            return i;
        }
        if (spare == 0xFFFFFFFFu && textures[i].rgba && tex_age(i) > 2u)
            spare = i;
    }
    /* The second copy is only made for entries that get a new version. */
    if (spare != 0xFFFFFFFFu && !textures[spare].rgba_alt) {
        if (tex_bytes + bytes <= tex_limit()
            && (textures[spare].rgba_alt = (u8 *)malloc(bytes)) != NULL)
            tex_bytes += bytes;
        else
            spare = 0xFFFFFFFFu;
    }
    if (spare != 0xFFFFFFFFu) {
        i = spare;
        memcpy(textures[i].rgba_alt, rgba, bytes);
        {   u8 *now_live = textures[i].rgba_alt;
            textures[i].rgba_alt = textures[i].rgba;
            __atomic_store_n(&textures[i].rgba, now_live, __ATOMIC_RELEASE);
        }
        textures[i].hash = hash;
        textures[i].rec_seq = tex_rec_seq;
        __atomic_store_n(&textures[i].hd, 0u, __ATOMIC_RELEASE);
        __atomic_add_fetch(&textures[i].generation, 1, __ATOMIC_RELEASE);
        return i;
    }
    tex_candidates(w, h, &old, &hollow);
    if (tex_bytes + bytes > tex_limit() && old != 0xFFFFFFFFu) {
        static int said;
        if (!said) {
            said = 1;
            ps2_log("vk: decoded-texture store full (%u slots, %.1f MB); "
                    "textures not drawn lately now make room for new ones",
                    ntextures, (double)tex_bytes / (1024.0 * 1024.0));
        }
        tex_empty(old);
        stat_tex_recycled++;
        hollow = old;
    }
    if (tex_bytes + bytes > tex_limit()
        || (hollow == 0xFFFFFFFFu && ntextures >= VK_MAX_TEXTURES)) {
        tex_trim(bytes);
        tex_candidates(w, h, &old, &hollow);
    }
    if (tex_bytes + bytes > tex_limit()
        || (hollow == 0xFFFFFFFFu && ntextures >= VK_MAX_TEXTURES)) {
        static int said;
        stat_tex_refused++;
        if (!said) {
            said = 1;
            ps2_log("vk: decoded-texture store exhausted -- %u slots, %.1f MB of "
                    "%.0f MB, nothing old enough to give up, and a %ux%u one did "
                    "not fit.  Draws using it render untextured (white).",
                    ntextures, (double)tex_bytes / (1024.0 * 1024.0),
                    (double)tex_limit() / (1024.0 * 1024.0), w, h);
        }
        return 0xFFFFFFFFu;
    }
    {   u8 *px = (u8 *)malloc(bytes);
        if (!px) return 0xFFFFFFFFu;
        memcpy(px, rgba, bytes);
        i = hollow != 0xFFFFFFFFu ? hollow : ntextures;
        if (i == ntextures) {
            textures[i].levels = 0;
            textures[i].uploaded_gen = 0;
        }
        textures[i].w = w;
        textures[i].h = h;
        textures[i].owner_gen = textures[i].generation + 1u;
        __atomic_store_n(&textures[i].rgba, px, __ATOMIC_RELEASE);
    }
    textures[i].key = key;
    textures[i].hash = hash;
    textures[i].rec_seq = tex_rec_seq;
    if (i == ntextures) ntextures++;
    tex_index_add(i);
    /* Counting on from the slot's last version makes the renderer upload again. */
    __atomic_add_fetch(&textures[i].generation, 1, __ATOMIC_RELEASE);
    tex_bytes += bytes;
    return i;
}

void ps2_vk_texture_replace(u32 idx, u32 ref) {
    if (idx >= ntextures) return;
    if (ref)
        ps2_texhd_set_original(ref, textures[idx].rgba,
                               textures[idx].w, textures[idx].h);
    __atomic_store_n(&textures[idx].hd, ref, __ATOMIC_RELEASE);
}
