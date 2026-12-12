#ifndef RN_H
#define RN_H

#include "ps2_runtime.h"

#ifdef __cplusplus
extern "C" {
#endif

enum {
    RN_EMIT_NONE      = 0,
    RN_EMIT_DRAWCTRL  = 1,
    RN_EMIT_OTHEAD    = 2,
    RN_EMIT_OFFCHAIN  = 3,
    RN_EMIT_UNOWNED   = 4,
    RN_EMIT_FIRST     = 8,
    RN_EMIT_MAX       = 4096
};

enum {
    RN_TAG_EMITTER = 0,
    RN_TAG_SCENE   = 1,
    RN_TAG_DEFINE  = 2
};

enum {
    RN_VIA_OT      = 0,
    RN_VIA_2D      = 1,
    RN_VIA_DIRECT  = 2,
    RN_VIA_WRITER  = 3
};

typedef struct rn_emitter {
    u32 site;
    u32 func;
    u32 via;
    u32 bucket;
    u32 table;
    u64 ranges;
    u64 bytes;
} rn_emitter;

u32               rn_emitter_count(void);
const rn_emitter *rn_emitter_get(u32 id);
void              rn_emitter_define(u32 id, u32 site, u32 func, u32 via);
const char       *rn_emitter_name(u32 id, char *buf, size_t cap);

extern u32 rn_gs_emitter;

void rn_gs_tag(u32 kind, u32 a, u32 b);

enum { RN_PRIM_POINT = 0, RN_PRIM_LINE, RN_PRIM_TRI, RN_PRIM_SPRITE };
struct ps2_vk_state;
struct ps2_vk_vertex;
extern int rn_census_on;
void rn_census_prim_slow(const struct ps2_vk_state *st, int kind,
                         const struct ps2_vk_vertex *v, int n, int native);
static inline void rn_census_prim(const struct ps2_vk_state *st, int kind,
                                  const struct ps2_vk_vertex *v, int n, int native) {
    if (rn_census_on) rn_census_prim_slow(st, kind, v, n, native);
}
void rn_census_frame(void);

extern int rn_dump_on;
void rn_dump_init(void);
void rn_dump_frame(void);
void rn_dump_tag(u32 kind, u32 a, u32 b);
void rn_dump_vif(u32 code, u32 tops, u32 cl, u32 wl, u32 tpc, const u8 *mem,
                 const u8 *micro);
void rn_dump_xgkick(u32 addr, const u8 *mem, u32 mem_size);
void rn_dump_gsreg(u32 reg, u64 val);

extern int rn_vp_mode;
extern int rn_vp_dirty;
void rn_vp_init(void);
int  rn_vp_run(struct ps2_vu *vu, u32 start);
void rn_vp_kick(struct ps2_vu *vu, u32 addr);
void rn_vp_report(void);
int  rn_vp_upload(struct ps2_vu *vu, u32 start);
void rn_vp_verify_stats(int prog, u64 out[7]);
struct ps2_vu *ps2_vu1_test_vu(void);
void ps2_vu1_test_run(u32 start);
int rn_vp_resident_slot(void);
const char *rn_vp_prog_name(int slot);
extern int rn_census_vu_prog;
extern int rn_census_native_prog;
extern int rn_vu_kicking;

void rn_report(void);
void rn_census_report(const char *why);

#ifdef __cplusplus
}
#endif

#endif
