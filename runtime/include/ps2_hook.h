#ifndef PS2_HOOK_H
#define PS2_HOOK_H

#include "ps2_runtime.h"

#ifdef __cplusplus
extern "C" {
#endif

#define HOOK_MAX_CALL_DEPTH 256

/* A 64-bit FNV-1a fingerprint of guest words, taken byte by byte in memory
 * order.  Hooks at fixed addresses use it to confirm that the address holds the
 * code they were written for, without the source keeping a copy of that code. */
#define PS2_CODE_HASH_INIT 0xCBF29CE484222325ull

static inline u64 ps2_code_hash_word(u64 h, u32 addr) {
    u32 w = ps2_r32(addr);
    for (int b = 0; b < 4; b++) {
        h ^= (w >> (8 * b)) & 0xFFu;
        h *= 0x100000001B3ull;
    }
    return h;
}

static inline u64 ps2_code_hash(u32 addr, u32 nwords) {
    u64 h = PS2_CODE_HASH_INIT;
    for (u32 i = 0; i < nwords; i++) h = ps2_code_hash_word(h, addr + 4u * i);
    return h;
}

typedef int (*ps2_hook_fn)(ps2_ctx *ctx, void *user);

int  ps2_hook_init(void);

int  ps2_hook_before(u32 guest_addr, ps2_hook_fn fn, void *user,
                     int priority, const char *owner);
int  ps2_hook_replace(u32 guest_addr, ps2_hook_fn fn, void *user,
                      int priority, const char *owner);
int  ps2_hook_after(u32 guest_addr, ps2_hook_fn fn, void *user,
                    int priority, const char *owner);

int  ps2_hook_redirect(u32 from_guest, u32 to_guest, int priority,
                       const char *owner);

int  ps2_hook_remove(int handle);

void ps2_hook_call_original(u32 guest_addr, ps2_ctx *ctx);

u32  ps2_hook_entry_arg(int n, int *ok);

void ps2_hook_report(void);

#ifdef __cplusplus
}
#endif

#endif
