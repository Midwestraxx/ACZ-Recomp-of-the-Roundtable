/* Looks for a newer release of this project on GitHub.  Installing one is left
 * to tools/setup/update_windows.ps1, which runs once the game has closed: every
 * player builds the game from their own disc. */
#ifndef PS2_UPDATE_H
#define PS2_UPDATE_H

#ifdef __cplusplus
extern "C" {
#endif

enum { PS2_UPDATE_IDLE, PS2_UPDATE_CHECKING, PS2_UPDATE_CURRENT, PS2_UPDATE_NEWER,
       PS2_UPDATE_FAILED };

void ps2_update_check(void);          /* starts a check on a thread of its own */
int ps2_update_state(void);           /* PS2_UPDATE_* */
const char *ps2_update_latest(void);  /* the newest release's tag, once known */

int ps2_update_can_install(void);     /* this is a build Setup-ACZero.bat made */
int ps2_update_unfinished(void);      /* the last update was cut off before its end */
int ps2_update_install(void);         /* starts the updater; the caller then quits */

/* For the check and its test.  Compares up to three numbers of a tag such as
 * "v1.10"; 1 when tag is newer, 0 when not or when it is not a version. */
int ps2_update_is_newer(const char *tag, const char *current);
/* The tag at the end of a ".../releases/tag/<tag>" address; 0 when there is none. */
int ps2_update_tag(const char *address, char *out, unsigned cap);

#ifdef __cplusplus
}
#endif
#endif
