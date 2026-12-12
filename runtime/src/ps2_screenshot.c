/* F12 screenshots.  See ps2_screenshot.h. */
#include "ps2_screenshot.h"
#include "ps2_capture.h"                 /* ps2_mkdir_p */
#include "ps2_settings.h"
#include "ps2_texdump.h"                 /* ps2_png_write */

#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

typedef struct {
    u8 *rgba;
    u32 w, h;
    char path[1024];
} shot_job;

/* "screenshots" beside the settings file, or in the working folder. */
static void shot_dir(char *out, size_t n) {
    const char *cfg = ps2_settings_path();
    const char *slash = NULL;
    for (const char *p = cfg; p && *p; p++)
        if (*p == '/' || *p == '\\') slash = p;
    if (slash) snprintf(out, n, "%.*s/screenshots", (int)(slash - cfg), cfg);
    else snprintf(out, n, "screenshots");
}

static void *shot_write(void *arg) {
    shot_job *j = (shot_job *)arg;
    if (ps2_png_write(j->path, j->rgba, j->w, j->h, 6, NULL))
        ps2_log("screenshot: saved %s (%ux%u)", j->path, j->w, j->h);
    else
        ps2_log("screenshot: could not write %s", j->path);
    free(j->rgba);
    free(j);
    return NULL;
}

void ps2_screenshot_save(const u8 *px, u32 w, u32 h, int bgra) {
    char dir[960], stamp[32];
    time_t t = time(NULL);
    shot_job *j;
    pthread_t th;
    if (!px || !w || !h) return;
    j = (shot_job *)calloc(1, sizeof *j);
    if (!j) return;
    j->rgba = (u8 *)malloc((size_t)w * h * 4u);
    if (!j->rgba) { free(j); return; }
    for (size_t i = 0, n = (size_t)w * h; i < n; i++) {
        const u8 *s = px + i * 4u;
        u8 *d = j->rgba + i * 4u;
        d[0] = bgra ? s[2] : s[0];
        d[1] = s[1];
        d[2] = bgra ? s[0] : s[2];
        d[3] = 255;                      /* the window has no transparency */
    }
    j->w = w;
    j->h = h;
    shot_dir(dir, sizeof dir);
    ps2_mkdir_p(dir);
    strftime(stamp, sizeof stamp, "%Y-%m-%d_%H-%M-%S", localtime(&t));
    for (int k = 1; k < 100; k++) {
        FILE *have;
        if (k == 1) snprintf(j->path, sizeof j->path, "%s/aczero_%s.png", dir, stamp);
        else snprintf(j->path, sizeof j->path, "%s/aczero_%s_%d.png", dir, stamp, k);
        have = fopen(j->path, "rb");
        if (!have) break;
        fclose(have);
    }
    if (pthread_create(&th, NULL, shot_write, j) == 0) pthread_detach(th);
    else shot_write(j);
}
