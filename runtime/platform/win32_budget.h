// Per-process working-set limits are not inherited by CreateProcess. Restore the game budget at startup and
// apply a separate worker budget while a worker is suspended. No virtual-commit or system/pagefile settings change.
#ifndef TOTK_WIN32_BUDGET_H
#define TOTK_WIN32_BUDGET_H
#include <windows.h>
#include <stdlib.h>
#include <wchar.h>

// 0: no launch policy; positive: applied MiB; -1: invalid policy or Win32 failure (GetLastError).
static int win32_apply_resident_budget(HANDLE process, const wchar_t *variable) {
    wchar_t value[32], *end;
    DWORD n = GetEnvironmentVariableW(variable, value, sizeof value / sizeof *value);
    if (!n) return 0;
    if (n >= sizeof value / sizeof *value) { SetLastError(ERROR_INVALID_PARAMETER); return -1; }
    unsigned long mib = wcstoul(value, &end, 10);
    if (!*value || *end || mib < 64 || mib > 3800) { SetLastError(ERROR_INVALID_PARAMETER); return -1; }
    SIZE_T minimum, maximum, wanted = (SIZE_T)mib << 20;
    DWORD flags;
    if (!SetProcessWorkingSetSizeEx(process, (SIZE_T)16 << 20, wanted,
                                    QUOTA_LIMITS_HARDWS_MIN_DISABLE | QUOTA_LIMITS_HARDWS_MAX_ENABLE) ||
        !GetProcessWorkingSetSizeEx(process, &minimum, &maximum, &flags)) return -1;
    if (!(flags & QUOTA_LIMITS_HARDWS_MAX_ENABLE) || maximum > wanted) {
        SetLastError(ERROR_INVALID_PARAMETER);
        return -1;
    }
    return (int)mib;
}
#endif
