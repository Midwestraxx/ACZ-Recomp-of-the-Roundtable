#ifndef RN_INT_H
#define RN_INT_H

#include "ps2_runtime.h"
#include "ps2_vk.h"
#include "rn.h"

extern u32 ps2_gs_frame_count;
void ps2_gs_write_reg(u32 reg, u64 val);
u64  ps2_gs_cur_tex0(void);
u64  ps2_gs_cur_frame(void);
u64  ps2_gs_cur_zbuf(void);
void ps2_gs_native_vertex(float x, float y, double z, float fog, int kind, int adc);
void ps2_gs_native_tex_report(void);

rn_emitter *rn_emitter_mut(u32 id);

#endif
