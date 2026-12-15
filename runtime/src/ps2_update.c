/* The update check.  GitHub answers a project's releases/latest page with a
 * redirect to the newest release, whose address ends in its tag; that address
 * is all the check reads.  The request carries no information about the player
 * beyond what any web request does. */
#include "ps2_update.h"
#include "ps2_version.h"
#include "ps2_runtime.h"

#include <pthread.h>
#include <stdatomic.h>
#include <stdio.h>
#include <string.h>

static atomic_int state = PS2_UPDATE_IDLE;
static char latest[32];               /* written before state says NEWER or CURRENT */

static int numbers(const char *s, unsigned n[3]) {
    n[0] = n[1] = n[2] = 0;
    if (*s == 'v' || *s == 'V') s++;
    if (*s < '0' || *s > '9') return 0;
    for (int i = 0; i < 3; i++) {
        while (*s >= '0' && *s <= '9') {
            if (n[i] < 100000u) n[i] = n[i] * 10u + (unsigned)(*s - '0');
            s++;
        }
        if (*s != '.' || s[1] < '0' || s[1] > '9') break;
        s++;
    }
    return 1;
}

int ps2_update_is_newer(const char *tag, const char *current) {
    unsigned a[3], b[3];
    if (!numbers(tag, a) || !numbers(current, b)) return 0;
    for (int i = 0; i < 3; i++)
        if (a[i] != b[i]) return a[i] > b[i];
    return 0;
}

int ps2_update_tag(const char *address, char *out, unsigned cap) {
    static const char mark[] = "/releases/tag/";
    const char *s = strstr(address, mark);
    unsigned n = 0;
    if (!s) return 0;
    for (s += sizeof mark - 1; *s; s++) {
        int ok = (*s >= '0' && *s <= '9') || (*s >= 'a' && *s <= 'z')
                 || (*s >= 'A' && *s <= 'Z') || *s == '.' || *s == '-' || *s == '_';
        if (!ok || n + 1u >= cap) return 0;
        out[n++] = *s;
    }
    out[n] = 0;
    return n > 0;
}

int ps2_update_state(void) { return atomic_load(&state); }

const char *ps2_update_latest(void) {
    int s = ps2_update_state();
    return s == PS2_UPDATE_NEWER || s == PS2_UPDATE_CURRENT ? latest : "";
}

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <winhttp.h>

#define WIDE2(x) L##x
#define WIDE(x)  WIDE2(x)

static int newest_release(char *address, int cap) {
    wchar_t where[512];
    DWORD bytes = sizeof where, policy = WINHTTP_DISABLE_REDIRECTS;
    HINTERNET s, c = NULL, r = NULL;
    int ok = 0;
    s = WinHttpOpen(L"ACZ-Recomp/" WIDE(PS2_VERSION), WINHTTP_ACCESS_TYPE_AUTOMATIC_PROXY,
                    WINHTTP_NO_PROXY_NAME, WINHTTP_NO_PROXY_BYPASS, 0);
    if (!s) return 0;
    WinHttpSetTimeouts(s, 5000, 5000, 5000, 5000);
    c = WinHttpConnect(s, WIDE(PS2_PROJECT_HOST), INTERNET_DEFAULT_HTTPS_PORT, 0);
    if (c)
        r = WinHttpOpenRequest(c, L"HEAD", WIDE(PS2_PROJECT_PATH) L"/releases/latest", NULL,
                               WINHTTP_NO_REFERER, WINHTTP_DEFAULT_ACCEPT_TYPES,
                               WINHTTP_FLAG_SECURE);
    if (r && WinHttpSetOption(r, WINHTTP_OPTION_DISABLE_FEATURE, &policy, sizeof policy)
        && WinHttpSendRequest(r, WINHTTP_NO_ADDITIONAL_HEADERS, 0, WINHTTP_NO_REQUEST_DATA, 0, 0, 0)
        && WinHttpReceiveResponse(r, NULL)
        && WinHttpQueryHeaders(r, WINHTTP_QUERY_LOCATION, WINHTTP_HEADER_NAME_BY_INDEX, where,
                               &bytes, WINHTTP_NO_HEADER_INDEX))
        ok = WideCharToMultiByte(CP_UTF8, 0, where, -1, address, cap, NULL, NULL) > 0;
    if (r) WinHttpCloseHandle(r);
    if (c) WinHttpCloseHandle(c);
    WinHttpCloseHandle(s);
    return ok;
}
/* The project folder, when this program is its build\\aczero\\build\\zero\\aczero.exe
 * and the updater is there.  A git checkout is updated with git instead. */
static int project_folder(wchar_t *root, wchar_t *script, size_t cap) {
    static const wchar_t under[] = L"\\build\\aczero\\build\\zero\\";
    wchar_t path[MAX_PATH * 2], *s, *end;
    DWORD n = GetModuleFileNameW(NULL, path, MAX_PATH * 2);
    if (!n || n >= MAX_PATH * 2 || !(s = wcsrchr(path, L'\\'))) return 0;
    s[1] = 0;
    n = (DWORD)wcslen(path);
    if (n <= wcslen(under)) return 0;
    end = path + n - wcslen(under);
    if (_wcsicmp(end, under)) return 0;
    *end = 0;
    if (wcslen(path) + 64u > cap) return 0;
    wcscpy(root, path);
    wcscat(wcscpy(script, path), L"\\.git");
    if (GetFileAttributesW(script) != INVALID_FILE_ATTRIBUTES) return 0;
    wcscat(wcscpy(script, path), L"\\tools\\setup\\update_windows.ps1");
    return GetFileAttributesW(script) != INVALID_FILE_ATTRIBUTES;
}

int ps2_update_can_install(void) {
    static int known = -1;
    wchar_t root[MAX_PATH * 2], script[MAX_PATH * 2];
    if (known < 0) known = project_folder(root, script, MAX_PATH * 2);
    return known;
}

int ps2_update_unfinished(void) {
    static int known = -1;
    wchar_t root[MAX_PATH * 2], path[MAX_PATH * 2];
    if (known < 0) {
        known = project_folder(root, path, MAX_PATH * 2);
        if (known) {
            wcscat(wcscpy(path, root), L"\\build\\update\\unfinished.txt");
            known = GetFileAttributesW(path) != INVALID_FILE_ATTRIBUTES;
        }
        if (PS2_DEVENV("PS2_UPDATE_CUT")) known = 1;
    }
    return known;
}

int ps2_update_install(void) {
    wchar_t root[MAX_PATH * 2], script[MAX_PATH * 2], shell[MAX_PATH], cmd[MAX_PATH * 4];
    STARTUPINFOW si = { .cb = sizeof si };
    PROCESS_INFORMATION pi;
    UINT n = GetSystemDirectoryW(shell, MAX_PATH);
    if (!project_folder(root, script, MAX_PATH * 2) || !n || n + 48u > MAX_PATH) return 0;
    wcscat(shell, L"\\WindowsPowerShell\\v1.0\\powershell.exe");
    _snwprintf(cmd, MAX_PATH * 4, L"\"%ls\" -NoProfile -ExecutionPolicy Bypass -File \"%ls\" "
               L"-WaitFor %lu", shell, script, (unsigned long)GetCurrentProcessId());
    cmd[MAX_PATH * 4 - 1] = 0;
    if (!CreateProcessW(shell, cmd, NULL, NULL, FALSE, CREATE_NEW_CONSOLE, NULL, root, &si, &pi)) {
        ps2_log("update: the updater did not start (%lu)", (unsigned long)GetLastError());
        return 0;
    }
    ps2_log("update: the updater has started; the game closes");
    CloseHandle(pi.hThread);
    CloseHandle(pi.hProcess);
    return 1;
}
#else
int ps2_update_can_install(void) { return 0; }
int ps2_update_unfinished(void) { return 0; }
int ps2_update_install(void) { return 0; }
static int newest_release(char *address, int cap) { (void)address; (void)cap; return 0; }
#endif

static void *check_main(void *arg) {
    char address[1024], tag[sizeof latest];
    const char *test = PS2_DEVENV("PS2_UPDATE_TEST");      /* an address, for trying the menu */
    (void)arg;
    if (test) snprintf(address, sizeof address, "%s", test);
    if ((!test && !newest_release(address, sizeof address)) || !ps2_update_tag(address, tag, sizeof tag)) {
        ps2_log("update: could not ask GitHub for the newest release");
        atomic_store(&state, PS2_UPDATE_FAILED);
        return NULL;
    }
    int newer = ps2_update_is_newer(tag, PS2_VERSION);
    memcpy(latest, tag, sizeof latest);
    ps2_log("update: this is %s, the newest release is %s", PS2_VERSION, tag);
    atomic_store(&state, newer ? PS2_UPDATE_NEWER : PS2_UPDATE_CURRENT);
    return NULL;
}

void ps2_update_check(void) {
    pthread_t th;
    int was = atomic_load(&state);
    if (was == PS2_UPDATE_CHECKING
        || !atomic_compare_exchange_strong(&state, &was, PS2_UPDATE_CHECKING)) return;
    if (pthread_create(&th, NULL, check_main, NULL)) {
        atomic_store(&state, PS2_UPDATE_FAILED);
        return;
    }
    pthread_detach(th);
}
