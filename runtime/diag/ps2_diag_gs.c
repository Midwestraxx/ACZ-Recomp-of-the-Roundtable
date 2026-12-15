/* Watches on video memory, the VIF, VU1 and guest memory.  All log to the log.
 *
 * PS2_WATCH_VRAM=<byte offset>   writes, transfers and palette reads there
 * PS2_TRACE_VIF=<n>              the first n VIF codes of each unit
 * PS2_VU_WATCH=<insn>[,<n>]      VU1 flags and registers at that instruction
 * PS2_WATCH_MEM=<addr>[:<last>]  every guest store to those words */
#include "ps2_diag.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* ---- video memory ---- */
static u32 vram_at(void) {
    static u32 at;
    static int ready;
    if (!ready) {
        const char *e = getenv("PS2_WATCH_VRAM");
        at = e ? (u32)strtoul(e, NULL, 0) : 0xFFFFFFFFu;
        ready = 1;
    }
    return at;
}

int ps2_diag_vram_watching(void) { return vram_at() != 0xFFFFFFFFu; }

void ps2_diag_vram_write(u64 frame, u32 off, u32 value, u32 psm, u32 base,
                         u32 bw, u32 x, u32 y) {
    if (off != vram_at()) return;
    if (bw)
        ps2_log("watch: frame %llu  write %08X psm=%u via base=%u bw=%u (%u,%u)",
                (unsigned long long)frame, value, psm, base, bw, x, y);
    else
        ps2_log("watch: frame %llu  write %08X psm=%u via base=%u (%u,%u)",
                (unsigned long long)frame, value, psm, base, x, y);
}

void ps2_diag_vram_transfer(u64 frame, u32 dbp, u32 dbw, u32 psm, u32 w, u32 h) {
    if (dbp == vram_at())
        ps2_log("watch: frame %llu  transfer -> %u  dbw=%u psm=%u %ux%u",
                (unsigned long long)frame, dbp, dbw, psm, w, h);
}

void ps2_diag_vram_clut(u64 frame, const u8 *vram, u32 tbp, u32 psm, u32 tw,
                        u32 th, u32 cbp) {
    u32 first;
    if (cbp != vram_at()) return;
    memcpy(&first, vram + cbp, 4);
    ps2_log("watch: frame %llu  decode tbp=%u psm=%u %ux%u reads clut @%u = %08X",
            (unsigned long long)frame, tbp, psm, tw, th, cbp, first);
}

/* ---- VIF ---- */
void ps2_diag_vif_code(int unit, u32 code, const char *name) {
    static int budget = -1;
    static u64 seen[2];
    static int was_armed;
    if (budget < 0) {
        const char *e = getenv("PS2_TRACE_VIF");
        budget = e ? (int)strtol(e, NULL, 0) : 0;
    }
    if (budget <= 0) return;
    if (ps2_diag_armed && !was_armed) seen[0] = seen[1] = 0;
    was_armed = ps2_diag_armed;
    if (ps2_diag_armed && seen[unit & 1]++ < (u64)budget)
        ps2_log("vif%d: code %08X  cmd=%02X num=%u imm=%04X  %s%s", unit, code,
                (code >> 24) & 0x7Fu, (code >> 16) & 0xFFu, code & 0xFFFFu,
                name, (code >> 31) ? "  [i]" : "");
}

/* ---- VU1 ---- */
static u32 vu_pc = 0xFFFFFFFFu, vu_left;

int ps2_diag_vu_watching(void) {
    static int done;
    if (!done) {
        const char *e = getenv("PS2_VU_WATCH");
        done = 1;
        if (e) {
            const char *c = strchr(e, ',');
            vu_pc = (u32)strtoul(e, NULL, 0) * 8u;
            vu_left = c ? (u32)strtoul(c + 1, NULL, 0) : 24u;
            ps2_log("vu1: watching instruction %u (%u times)", vu_pc / 8u, vu_left);
        }
    }
    return vu_left != 0u;
}

int ps2_diag_vu_step(const ps2_vu *vu, u32 pc) {
    char line[256];
    int n = 0;
    if (pc != vu_pc || !vu_left) return 1;
    vu_left--;
    for (int i = 0; i < 16; i++)
        n += snprintf(line + n, sizeof line - (size_t)n, " %u:%u", i, vu->vi[i]);
    line[n] = 0;
    ps2_log("vu1 watch @%u  MAC=%04X STATUS=%03X CLIP=%06X  VF01=%g %g %g %g",
            pc / 8u, vu->mac, vu->status, vu->clip,
            (double)vu->vf[1].f[0], (double)vu->vf[1].f[1],
            (double)vu->vf[1].f[2], (double)vu->vf[1].f[3]);
    ps2_log("            VI:%s", line);
    return vu_left != 0u;
}

/* ---- guest memory ----
 * The store test itself is in ps2_runtime.h: it is part of every guest store of
 * the generated code, and costs 16-18% of it in a developer build. */
u32 ps2_watch_addr, ps2_watch_last;

void ps2_diag_mem_watch_init(void) {
    const char *w = getenv("PS2_WATCH_MEM");
    if (!w) return;
    const char *colon = strchr(w, ':');
    ps2_watch_addr = (u32)strtoul(w, NULL, 0) & ~3u;
    ps2_watch_last = colon ? ((u32)strtoul(colon + 1, NULL, 0) & ~3u)
                           : ps2_watch_addr;
    if (ps2_watch_last < ps2_watch_addr)
        ps2_watch_last = ps2_watch_addr;
    if (ps2_watch_last == ps2_watch_addr)
        ps2_log("watch: reporting every store to %08X", ps2_watch_addr);
    else
        ps2_log("watch: reporting every store to %08X..%08X",
                ps2_watch_addr, ps2_watch_last);
}

void ps2_diag_spr_write(u32 sadr, u32 qwc, u32 madr) {
    static u32 said;
    if (!ps2_watch_addr || (ps2_watch_addr & 0x80000000u)) return;
    const u32 lo = 0x70000000u + sadr, hi = lo + qwc * 16u - 1u;
    if (hi >= ps2_watch_addr && lo <= ps2_watch_last && said++ < 32u)
        ps2_log("watch: toSPR wrote %08X..%08X (madr=%08X qwc=%u)",
                lo, hi, madr, qwc);
}

void ps2_watch_hit(u32 addr, u64 val, int width) {
    static u64 hits;
    if (++hits > 4000) return;
    ps2_log("watch: %08X <- %0*llX (%d bytes) ra=%08X", addr, width * 2,
            (unsigned long long)val, width, ps2_cpu.r[31].uw[0]);
#if PS2_TRACE_CALLS
    {
        unsigned i;
        char line[256];
        int k = 0;
        for (i = 6; i > 0 && k < 200; i--) {
            u32 a = ps2_trace_ring[(ps2_trace_pos - i) & (PS2_TRACE_RING - 1)];
            const char *nm = ps2_symbol_name(a);
            k += snprintf(line + k, sizeof line - (size_t)k, " %08X%s%s", a,
                          nm ? ":" : "", nm ? nm : "");
        }
        ps2_log("   from%s", line);
    }
#endif
}
