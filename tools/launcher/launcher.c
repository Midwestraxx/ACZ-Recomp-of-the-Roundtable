/* Double-click launcher for the AC Zero build.  It lives in the project folder
 * and starts build\zero\aczero.exe with no console window.
 *
 * The disc image is the first line of disc_path.txt next to this program (the
 * path of your own ISO or extracted disc folder).  The last session's log is
 * kept as aczero_log.previous.txt. */
#include <windows.h>
#include <stdio.h>
#include <wchar.h>

#define PATH_LEN 2048
#define TITLE L"Ace Combat Zero"
/* No default location: the disc image is named in disc_path.txt. */
#define DEFAULT_ISO L"disc_path.txt (not found)"

static int fail(const wchar_t *what, const wchar_t *detail) {
    wchar_t msg[PATH_LEN + 512];
    _snwprintf(msg, PATH_LEN + 511, L"%ls\n\n%ls", what, detail);
    msg[PATH_LEN + 511] = 0;
    MessageBoxW(NULL, msg, TITLE, MB_OK | MB_ICONERROR);
    return 1;
}

static int exists(const wchar_t *p) {
    return GetFileAttributesW(p) != INVALID_FILE_ATTRIBUTES;
}

static void disc_path(wchar_t *out) {
    FILE *f = _wfopen(L"disc_path.txt", L"rb");
    char line[PATH_LEN];
    if (f) {
        if (fgets(line, sizeof line, f)) {
            char *s = line;
            size_t n;
            if (!strncmp(s, "\xEF\xBB\xBF", 3)) s += 3;
            n = strcspn(s, "\r\n");
            s[n] = 0;
            if (n >= 2 && s[0] == '"' && s[n - 1] == '"') { s[n - 1] = 0; s++; }
            if (*s && MultiByteToWideChar(CP_UTF8, 0, s, -1, out, PATH_LEN)) {
                fclose(f);
                return;
            }
        }
        fclose(f);
    }
    ExpandEnvironmentStringsW(DEFAULT_ISO, out, PATH_LEN);
}

int WINAPI wWinMain(HINSTANCE inst, HINSTANCE prev, PWSTR cmdline, int show) {
    wchar_t dir[PATH_LEN], iso[PATH_LEN], cmd[PATH_LEN * 3], game[PATH_LEN];
    SECURITY_ATTRIBUTES sa = { sizeof sa, NULL, TRUE };
    STARTUPINFOW si = { .cb = sizeof si };
    PROCESS_INFORMATION pi;
    HANDLE log, mutex;
    DWORD n, code = 0;
    (void)inst; (void)prev; (void)cmdline; (void)show;

    n = GetModuleFileNameW(NULL, dir, PATH_LEN);
    if (!n || n >= PATH_LEN) return fail(L"Cannot find the launcher's folder.", L"");
    *wcsrchr(dir, L'\\') = 0;
    if (!SetCurrentDirectoryW(dir)) return fail(L"Cannot open the game folder.", dir);

    /* A second copy could not open the memory card, and would replace the log. */
    mutex = CreateMutexW(NULL, TRUE, L"AceZeroRecompLauncher");
    if (mutex && GetLastError() == ERROR_ALREADY_EXISTS)
        return fail(L"The game is already running.", L"Close it before starting it again.");

    _snwprintf(game, PATH_LEN, L"%ls\\build\\zero\\aczero.exe", dir);
    if (!exists(game))
        return fail(L"The game has not been built. Run scripts\\build_zero.ps1 first.", game);
    if (!exists(L"generated-zero\\ps2_image.bin"))
        return fail(L"Game data is missing. Run scripts\\build_zero.ps1 first.", L"generated-zero\\ps2_image.bin");
    disc_path(iso);
    if (!exists(iso))
        return fail(L"The disc image was not found. To use another location, put its full path "
                    L"in a file named disc_path.txt next to this program.", iso);

    if (exists(L"aczero_log.txt"))
        MoveFileExW(L"aczero_log.txt", L"aczero_log.previous.txt", MOVEFILE_REPLACE_EXISTING);
    log = CreateFileW(L"aczero_log.txt", GENERIC_WRITE, FILE_SHARE_READ, &sa,
                      CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
    if (log == INVALID_HANDLE_VALUE)
        return fail(L"Cannot write the log. Is the game already running?", L"aczero_log.txt");

    _snwprintf(cmd, PATH_LEN * 3, L"\"%ls\" --data generated-zero --disc \"%ls\" --watchdog 0", game, iso);
    si.dwFlags = STARTF_USESTDHANDLES;
    si.hStdOutput = log;
    si.hStdError = log;
    si.hStdInput = NULL;
    if (!CreateProcessW(game, cmd, NULL, NULL, TRUE, CREATE_NO_WINDOW, NULL, dir, &si, &pi))
        return fail(L"Windows could not start the game.", game);
    CloseHandle(log);

    /* Wait, so that a crash is reported instead of the window just vanishing. */
    WaitForSingleObject(pi.hProcess, INFINITE);
    GetExitCodeProcess(pi.hProcess, &code);
    CloseHandle(pi.hThread);
    CloseHandle(pi.hProcess);
    if (code)
        return fail(L"The game stopped unexpectedly. Details are in aczero_log.txt "
                    L"in this folder:", dir);
    return 0;
}
