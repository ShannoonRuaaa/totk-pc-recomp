// Link against runtime/platform/win32.c to exercise the production restart and worker paths.
#include <windows.h>
#include <psapi.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "../runtime/platform/platform.h"

static int allocation(unsigned expected, const char *label) {
    SIZE_T lo, hi;
    DWORD flags;
    if (!GetProcessWorkingSetSizeEx(GetCurrentProcess(), &lo, &hi, &flags) ||
        hi != (SIZE_T)expected << 20 || !(flags & QUOTA_LIMITS_HARDWS_MAX_ENABLE)) return 10;
    SIZE_T size = (SIZE_T)700 << 20;
    volatile unsigned char *p = VirtualAlloc(NULL, size, MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE);
    if (!p) return 11;
    for (SIZE_T i = 0; i < size; i += 4096) p[i] = 1;
    PROCESS_MEMORY_COUNTERS pm = {.cb = sizeof pm};
    int ok = GetProcessMemoryInfo(GetCurrentProcess(), &pm, sizeof pm) &&
             pm.PeakWorkingSetSize < ((SIZE_T)expected + 8) << 20;
    printf("%s budget=%u peak=%.3f allocation=700 result=%s\n", label, expected,
           pm.PeakWorkingSetSize / 1048576.0, ok ? "pass" : "fail");
    fflush(stdout);
    VirtualFree((void *)p, 0, MEM_RELEASE);
    return ok ? 0 : 12;
}

int main(int argc, char **argv) {
    if (argc > 1 && !strcmp(argv[1], "--worker")) {
        int result = allocation(128, "worker");
        char line[32];
        if (!fgets(line, sizeof line, stdin) || strcmp(line, "budget-ping\n")) return 13;
        puts(result ? "FAIL" : "budget-pong");
        fflush(stdout);
        return result;
    }
    if (argc != 2) return 2; // argv[1] is the test result file, retained across plat_restart.
    if (plat_resident_budget() != 512) return 20;
    char second[16];
    if (!plat_getenv("TOTK_BUDGET_TEST_RESTARTED", second, sizeof second)) {
        plat_setenv("TOTK_BUDGET_TEST_RESTARTED", "1");
        return plat_restart() ? 0 : 21;
    }
    int waited = plat_restart_wait(10000);
    if (waited < 0) return 22;
    if (!freopen(argv[1], "w", stdout)) return 23;
    int result = allocation(512, "restarted-game");
    char exe[PLAT_PATH_MAX];
    uint32_t error;
    if (!plat_exe_path(exe, sizeof exe)) return 24;
    PlatChild *worker = plat_child_start(exe, "--worker", &error);
    if (!worker) { printf("worker-start-error=%lu\n", (unsigned long)error); return 25; }
    int sent = plat_child_write(worker, "budget-ping\n", 12);
    char reply[512] = {0};
    size_t used = 0;
    while (used + 1 < sizeof reply) {
        long got = plat_child_read(worker, reply + used, sizeof reply - used - 1);
        if (got <= 0) break;
        used += (size_t)got;
        if (strstr(reply, "budget-pong")) break;
    }
    plat_child_stop(worker);
    printf("%s", reply);
    if (!sent || !strstr(reply, "result=pass") || !strstr(reply, "budget-pong")) result = 26;
    // A malformed policy must reject a still-suspended worker, with an actionable Windows error.
    plat_setenv("TOTK_WORKER_RESIDENT_MIB", "invalid");
    worker = plat_child_start(exe, "--worker", &error);
    if (worker || error != ERROR_INVALID_PARAMETER) result = 27;
    plat_child_stop(worker);
    printf("production-platform-budget: %s (%d)\n", result ? "FAIL" : "PASS", result);
    return result;
}
