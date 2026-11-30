// Read DXCore's per-process committed/resident GPU bytes. No state-changing DXCore method is called.
// API and structures: Microsoft Windows SDK dxcore_interface.h (MIT), documented at
// https://learn.microsoft.com/windows/win32/api/dxcore_interface/ne-dxcore_interface-dxcoreadapterstate .
// With llvm-mingw, build with -fno-exceptions -fno-rtti and the Windows SDK um include directory after its own
// headers (-idirafter). This small probe needs no C++ runtime DLL beside it.
#include <windows.h>
#include <initguid.h>
#include <dxcore_interface.h>
#include <cstdio>
#include <cstdlib>

struct ProcessHandle { HANDLE value; ~ProcessHandle() { if (value) CloseHandle(value); } };

int main(int argc, char **argv) {
    if (argc != 2) return 2;
    char *end;
    unsigned long pid = std::strtoul(argv[1], &end, 10);
    if (!*argv[1] || *end || !pid) return 2;
    ProcessHandle process = {OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION | SYNCHRONIZE, FALSE, pid)};
    if (!process.value || WaitForSingleObject(process.value, 0) != WAIT_TIMEOUT) {
        std::puts("{\"available\":false,\"reason\":\"target process unavailable or already exited\"}");
        return 6;
    }
    HMODULE library = LoadLibraryExW(L"dxcore.dll", nullptr, LOAD_LIBRARY_SEARCH_SYSTEM32);
    using Create = HRESULT(WINAPI *)(REFIID, void **);
    auto create = library ? reinterpret_cast<Create>(GetProcAddress(library, "DXCoreCreateAdapterFactory")) : nullptr;
    if (!create) { std::puts("{\"available\":false,\"reason\":\"DXCore unavailable\"}"); return 3; }
    IDXCoreAdapterFactory *factory = nullptr;
    HRESULT hr = create(IID_IDXCoreAdapterFactory, reinterpret_cast<void **>(&factory));
    if (FAILED(hr)) { std::printf("{\"available\":false,\"hresult\":%lu}\n", (unsigned long)hr); return 3; }
    IDXCoreAdapterList *list = nullptr;
    const GUID attributes[] = {DXCORE_ADAPTER_ATTRIBUTE_D3D11_GRAPHICS};
    hr = factory->CreateAdapterList(1, attributes, IID_IDXCoreAdapterList, reinterpret_cast<void **>(&list));
    if (FAILED(hr)) {
        std::printf("{\"available\":false,\"reason\":\"adapter enumeration failed\",\"hresult\":%lu}\n", (unsigned long)hr);
        factory->Release(); return 4;
    }
    std::printf("{\"available\":true,\"pid\":%lu,\"adapters\":[", pid);
    bool first = true, any = false;
    for (uint32_t index = 0; index < list->GetAdapterCount(); ++index) {
        IDXCoreAdapter *adapter = nullptr;
        if (FAILED(list->GetAdapter(index, IID_IDXCoreAdapter, reinterpret_cast<void **>(&adapter)))) continue;
        if (!first) std::printf(",");
        first = false;
        bool supported = adapter->IsQueryStateSupported(DXCoreAdapterState::AdapterMemoryUsageByProcessBytes);
        std::printf("{\"index\":%u,\"process_memory_query_supported\":%s,\"segments\":[", index, supported ? "true" : "false");
        uint32_t physical = 1;
        if (adapter->IsPropertySupported(DXCoreAdapterProperty::PhysicalAdapterCount))
            adapter->GetProperty(DXCoreAdapterProperty::PhysicalAdapterCount, sizeof physical, &physical);
        if (!physical || physical > 32) physical = 1;
        bool first_segment = true;
        if (supported) for (uint32_t node = 0; node < physical; ++node) for (uint32_t type = 0; type < 2; ++type) {
            DXCoreProcessMemoryQueryInput input = {node, static_cast<DXCoreMemoryType>(type), static_cast<uint32_t>(pid)};
            DXCoreProcessMemoryQueryOutput output = {};
            HRESULT result = adapter->QueryState(DXCoreAdapterState::AdapterMemoryUsageByProcessBytes,
                                                sizeof input, &input, sizeof output, &output);
            bool ok = SUCCEEDED(result) && output.processQuerySucceeded;
            any |= ok;
            if (!first_segment) std::printf(",");
            first_segment = false;
            std::printf("{\"physical_index\":%u,\"type\":\"%s\",\"query_ok\":%s,\"hresult\":%lu,",
                        node, type ? "shared" : "dedicated", ok ? "true" : "false", (unsigned long)result);
            if (ok) std::printf("\"committed_bytes\":%llu,\"resident_bytes\":%llu}",
                                (unsigned long long)output.memoryUsage.committed,
                                (unsigned long long)output.memoryUsage.resident);
            else std::printf("\"committed_bytes\":null,\"resident_bytes\":null}");
        }
        std::printf("]}");
        adapter->Release();
    }
    std::puts("],\"scope\":\"GPU bytes reported by DXCore for this PID only; not a deduplicated CPU plus GPU physical-memory total.\"}");
    list->Release(); factory->Release(); FreeLibrary(library);
    return any ? 0 : 5;
}
