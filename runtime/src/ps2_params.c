#include "ps2_runtime.h"
#include "ps2_hle.h"
#include "ps2_hook.h"
#include "ps2_params.h"
#include "ps2_game.h"

#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct {
    char *name, *value;
    int priority;
    const char *owner;
} param_ov;

static param_ov *ovs;
static unsigned nov, cov;
static int started;

static const char *who(const char *owner) { return owner ? owner : "?"; }

static int find(const char *name) {
    for (unsigned i = 0; i < nov; i++)
        if (!strcmp(ovs[i].name, name)) return (int)i;
    return -1;
}

/* Named values ("params.txt", ac5.param) worked by hooking AC5's eight
 * parameter getters.  Ace Combat Zero's getters are not mapped, so overrides
 * are kept for the report but change nothing in the game. */
void ps2_params_start(void) {
    if (started || !nov) return;
    started = 1;
    ps2_log("param: %u override(s) kept, but named values are not available in "
            PS2_GAME_NAME "; they change nothing", nov);
}

int ps2_params_set(const char *name, const char *value, int priority,
                   const char *owner) {
    int idx;
    if (!name || !*name) return -1;
    idx = find(name);
    if (!value) {
        if (idx < 0 || strcmp(who(ovs[idx].owner), who(owner))) return -1;
        free(ovs[idx].name);
        free(ovs[idx].value);
        ovs[idx] = ovs[--nov];
        return 0;
    }
    if (idx >= 0) {
        param_ov *ov = &ovs[idx];
        if (strcmp(who(ov->owner), who(owner))) {
            if (ov->priority >= priority) {
                ps2_log("param: conflict on %s -- %s (priority %d) keeps it, so "
                        "%s (priority %d) does not set it", name, who(ov->owner),
                        ov->priority, who(owner), priority);
                return -1;
            }
            ps2_log("param: conflict on %s -- %s (priority %d) takes it from %s "
                    "(priority %d)", name, who(owner), priority, who(ov->owner),
                    ov->priority);
        }
        free(ov->value);
        ov->value = strdup(value);
        ov->priority = priority;
        ov->owner = owner;
        if (!ov->value) ps2_fatal("param: out of memory");
        return 0;
    }
    if (nov == cov) {
        param_ov *grown;
        cov = cov ? cov * 2u : 32u;
        grown = (param_ov *)realloc(ovs, cov * sizeof *ovs);
        if (!grown) ps2_fatal("param: out of memory");
        ovs = grown;
    }
    memset(&ovs[nov], 0, sizeof ovs[nov]);
    ovs[nov].name = strdup(name);
    ovs[nov].value = strdup(value);
    ovs[nov].priority = priority;
    ovs[nov].owner = owner;
    if (!ovs[nov].name || !ovs[nov].value) ps2_fatal("param: out of memory");
    nov++;
    if (!started && ps2_kernel_on_ee_thread()) ps2_params_start();
    return 0;
}

int ps2_params_load(const char *path, int priority, const char *owner) {
    char line[512];
    unsigned lineno = 0;
    int added = 0;
    FILE *fp = fopen(path, "r");
    if (!fp) return 0;
    while (fgets(line, sizeof line, fp)) {
        char *s = line, *eq, *name, *val, *e;
        lineno++;
        while (*s == ' ' || *s == '\t') s++;
        if (!*s || *s == '#' || *s == '\r' || *s == '\n') continue;
        eq = strchr(s, '=');
        if (!eq) {
            ps2_log("param: %s:%u: expected name = value", path, lineno);
            continue;
        }
        *eq = 0;
        name = s;
        e = eq;
        while (e > name && (e[-1] == ' ' || e[-1] == '\t')) *--e = 0;
        val = eq + 1;
        while (*val == ' ' || *val == '\t') val++;
        if (*val == '"') {
            char *close = strchr(val + 1, '"');
            if (!close) {
                ps2_log("param: %s:%u: unclosed quote", path, lineno);
                continue;
            }
            *close = 0;
            val++;
        } else {
            char *c = strchr(val, '#');
            if (c) *c = 0;
            e = val + strlen(val);
            while (e > val && (e[-1] == ' ' || e[-1] == '\t' || e[-1] == '\r'
                               || e[-1] == '\n'))
                *--e = 0;
        }
        if (!*name || strchr(name, ' ')) {
            ps2_log("param: %s:%u: '%s' is not a parameter name", path, lineno,
                    name);
            continue;
        }
        if (ps2_params_set(name, val, priority, owner) == 0) added++;
    }
    fclose(fp);
    ps2_log("param: %s: %d override(s) from %s", who(owner), added, path);
    return added;
}

void ps2_params_report(void) {
    if (!nov) return;
    ps2_log("---- params ----");
    for (unsigned i = 0; i < nov; i++)
        ps2_log("   %-40s = %-12s %s (priority %d), not applied", ovs[i].name,
                ovs[i].value, who(ovs[i].owner), ovs[i].priority);
}
