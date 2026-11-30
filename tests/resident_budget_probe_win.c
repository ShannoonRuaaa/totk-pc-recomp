// Exercise real Windows startup restoration and suspended worker limits without game data or a GPU.
#include <windows.h>
#include <psapi.h>
#include <stdio.h>
#include <string.h>
#include "../runtime/platform/win32_budget.h"

static int allocate_and_check(unsigned expected) {
    SIZE_T minimum, maximum;
    DWORD flags;
    if (!GetProcessWorkingSetSizeEx(GetCurrentProcess(), &minimum, &maximum, &flags) ||
        maximum != (SIZE_T)expected << 20 || !(flags & QUOTA_LIMITS_HARDWS_MAX_ENABLE)) return 10;
    SIZE_T bytes = (SIZE_T)700 << 20;
    volatile unsigned char *p = VirtualAlloc(NULL, bytes, MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE);
    if (!p) return 11;
    for (SIZE_T i = 0; i < bytes; i += 4096) p[i] = 1;
    PROCESS_MEMORY_COUNTERS pm = {.cb = sizeof pm};
    int ok = GetProcessMemoryInfo(GetCurrentProcess(), &pm, sizeof pm) &&
             pm.PeakWorkingSetSize < ((SIZE_T)expected + 8) << 20;
    printf("resident-budget-probe: expected %u MiB, peak %.3f MiB, committed allocation 700 MiB\n",
           expected, pm.PeakWorkingSetSize / 1048576.0);
    VirtualFree((void *)p, 0, MEM_RELEASE);
    return ok ? 0 : 12;
}

static int spawn(const wchar_t *mode, int worker) {
    wchar_t exe[32768], command[32768];
    if (!GetModuleFileNameW(NULL, exe, 32768)) return 20;
    if (_snwprintf(command, 32768, L"\"%ls\" %ls", exe, mode) < 0) return 21;
    STARTUPINFOW si = {.cb = sizeof si};
    PROCESS_INFORMATION pi = {0};
    if (!CreateProcessW(exe, command, NULL, NULL, TRUE, worker ? CREATE_SUSPENDED : 0, NULL, NULL, &si, &pi)) return 22;
    if (worker && (win32_apply_resident_budget(pi.hProcess, L"TOTK_WORKER_RESIDENT_MIB") != 128 ||
                   ResumeThread(pi.hThread) == (DWORD)-1)) {
        TerminateProcess(pi.hProcess, 23);
        WaitForSingleObject(pi.hProcess, INFINITE);
        CloseHandle(pi.hThread), CloseHandle(pi.hProcess);
        return 23;
    }
    CloseHandle(pi.hThread);
    DWORD code = 24;
    if (WaitForSingleObject(pi.hProcess, INFINITE) == WAIT_OBJECT_0) GetExitCodeProcess(pi.hProcess, &code);
    CloseHandle(pi.hProcess);
    return (int)code;
}

int main(int argc, char **argv) {
    // A worker simulates an external tool: it does not restore a game policy itself.
    if (argc > 1 && !strcmp(argv[1], "--worker-child")) return allocate_and_check(128);
    if (win32_apply_resident_budget(GetCurrentProcess(), L"TOTK_GAME_RESIDENT_MIB") != 512) return 30;
    if (argc > 1 && !strcmp(argv[1], "--relaunch-child")) return allocate_and_check(512);
    int rc = spawn(L"--relaunch-child", 0);
    return rc ? rc : spawn(L"--worker-child", 1);
}
