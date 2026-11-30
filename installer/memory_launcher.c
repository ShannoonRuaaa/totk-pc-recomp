// Start a game with a resident-memory budget before its first instruction. This limits the Windows working set,
// not virtual commit or GPU allocations outside the process. Paging may cost performance; no system settings change.
// API: https://learn.microsoft.com/windows/win32/api/memoryapi/nf-memoryapi-setprocessworkingsetsizeex
#define UNICODE
#define _UNICODE
#include <windows.h>
#include <shellapi.h>
#include <stdio.h>
#include <stdlib.h>
#include <wchar.h>

// Windows command-line quoting: double backslashes before quotes and before the closing quote.
static int append_arg(wchar_t *out, size_t *used, size_t cap, const wchar_t *arg) {
#define PUT(ch) do { if (*used + 1 >= cap) return 0; out[(*used)++] = (ch); } while (0)
    if (*used) PUT(L' ');
    PUT(L'"');
    for (;;) {
        size_t slashes = 0;
        while (*arg == L'\\') slashes++, arg++;
        size_t count = (*arg == L'"' || !*arg) ? slashes * 2 : slashes;
        for (size_t i = 0; i < count; i++) PUT(L'\\');
        if (!*arg) break;
        if (*arg == L'"') PUT(L'\\');
        PUT(*arg++);
    }
    PUT(L'"');
    out[*used] = 0;
#undef PUT
    return 1;
}

int main(void) {
    int argc = 0;
    wchar_t **argv = CommandLineToArgvW(GetCommandLineW(), &argc);
    if (!argv) return 2;
    if (argc < 5 || wcscmp(argv[1], L"--resident-mib") || wcscmp(argv[3], L"--")) {
        fputs("usage: totk_memory_launcher --resident-mib 3328 -- game.exe [arguments]\n", stderr);
        LocalFree(argv);
        return 2;
    }
    wchar_t *end;
    unsigned long mib = wcstoul(argv[2], &end, 10);
    if (!*argv[2] || *end || mib < 512 || mib > 3800) {
        fputs("resident budget must be 512..3800 MiB\n", stderr);
        LocalFree(argv);
        return 2;
    }
    wchar_t *command = calloc(32768, sizeof *command);
    size_t used = 0;
    if (!command) { LocalFree(argv); return 2; }
    for (int i = 4; i < argc; i++) {
        if (!append_arg(command, &used, 32768, argv[i])) {
            fputs("game command line is too long\n", stderr);
            free(command); LocalFree(argv); return 2;
        }
    }
    STARTUPINFOW startup = {.cb = sizeof startup};
    PROCESS_INFORMATION child = {0};
    if (!SetEnvironmentVariableW(L"TOTK_GAME_RESIDENT_MIB", argv[2]) ||
        !SetEnvironmentVariableW(L"TOTK_WORKER_RESIDENT_MIB", L"128")) {
        fprintf(stderr, "could not set child memory policy: %lu\n", GetLastError());
        free(command); LocalFree(argv); return 2;
    }
    if (!CreateProcessW(argv[4], command, NULL, NULL, TRUE, CREATE_SUSPENDED, NULL, NULL, &startup, &child)) {
        fprintf(stderr, "game creation failed: %lu\n", GetLastError());
        free(command); LocalFree(argv); return 2;
    }
    free(command);
    LocalFree(argv);
    SIZE_T minimum = (SIZE_T)32 << 20, maximum = (SIZE_T)mib << 20, got_min, got_max;
    DWORD flags = 0;
    // Disable a hard minimum; enable the hard maximum. Fail closed if Windows cannot apply or confirm it.
    int ok = SetProcessWorkingSetSizeEx(child.hProcess, minimum, maximum,
                                       QUOTA_LIMITS_HARDWS_MIN_DISABLE | QUOTA_LIMITS_HARDWS_MAX_ENABLE) &&
             GetProcessWorkingSetSizeEx(child.hProcess, &got_min, &got_max, &flags) &&
             (flags & QUOTA_LIMITS_HARDWS_MAX_ENABLE) && got_max <= maximum;
    if (!ok) {
        fprintf(stderr, "could not establish the resident-memory budget: %lu\n", GetLastError());
        TerminateProcess(child.hProcess, 2);
        WaitForSingleObject(child.hProcess, INFINITE);
        CloseHandle(child.hThread); CloseHandle(child.hProcess);
        return 2;
    }
    printf("resident budget: %lu MiB, applied before game start; paging remains available\n", mib);
    fflush(stdout);
    if (ResumeThread(child.hThread) == (DWORD)-1) {
        fprintf(stderr, "could not resume game: %lu\n", GetLastError());
        TerminateProcess(child.hProcess, 2);
        WaitForSingleObject(child.hProcess, INFINITE);
        CloseHandle(child.hThread); CloseHandle(child.hProcess);
        return 2;
    }
    CloseHandle(child.hThread);
    DWORD code = 2;
    if (WaitForSingleObject(child.hProcess, INFINITE) == WAIT_OBJECT_0)
        GetExitCodeProcess(child.hProcess, &code);
    CloseHandle(child.hProcess);
    return (int)code;
}
