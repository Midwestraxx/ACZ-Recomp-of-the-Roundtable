/* "Fix jet jumping in replays": AC Zero's two orientation
 * slerps, run rounding toward zero.  Off by default. */
#ifndef PS2_JETFIX_H
#define PS2_JETFIX_H

#include "ps2_runtime.h"

#ifdef __cplusplus
extern "C" {
#endif

void ps2_jetfix_attach(void);      /* after the image is loaded */
int  ps2_jetfix_available(void);   /* both hooks are in place */

/* Around anything that can run other guest or host code from inside a guest
 * function (preemption): put this thread back in its own rounding mode, and
 * afterwards back in the slerp's.  Both do nothing outside a fixed call. */
int  ps2_jetfix_pause(void);
void ps2_jetfix_resume(int paused);

/* The counter, on with PS2_JET_SLERP=1 (observe) or 2 (observe, fix forced). */
void ps2_jetfix_count_init(void);
void ps2_jetfix_field(void);       /* once a field, on the delivering thread */
void ps2_jetfix_report(void);

#ifdef __cplusplus
}
#endif

#endif
