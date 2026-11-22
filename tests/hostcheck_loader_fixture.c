// Synthetic Vulkan loader for the hostcheck subprocess tests. No GPU or game data is accessed.
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <windows.h>
#define VK_NO_PROTOTYPES
#include <vulkan/vulkan.h>

static int mode(const char *name) {
    const char *value = getenv("HOSTCHECK_FIXTURE");
    return value && !strcmp(value, name);
}

static void crash(void) {
    RaiseException(EXCEPTION_ACCESS_VIOLATION, EXCEPTION_NONCONTINUABLE, 0, NULL);
}

static VKAPI_ATTR VkResult VKAPI_CALL create_instance(const VkInstanceCreateInfo *info,
                                                     const VkAllocationCallbacks *allocator, VkInstance *instance) {
    (void)info;
    (void)allocator;
    if (mode("crash-create")) crash();
    *instance = (VkInstance)(uintptr_t)1;
    return VK_SUCCESS;
}

static VKAPI_ATTR VkResult VKAPI_CALL enumerate_devices(VkInstance instance, uint32_t *count,
                                                       VkPhysicalDevice *devices) {
    (void)instance;
    if (mode("crash-enumerate")) crash();
    if (mode("enumerate-error")) return VK_ERROR_INITIALIZATION_FAILED;
    if (*count && devices) devices[0] = (VkPhysicalDevice)(uintptr_t)2;
    *count = 1;
    return VK_SUCCESS;
}

static VKAPI_ATTR void VKAPI_CALL properties(VkPhysicalDevice device, VkPhysicalDeviceProperties *out) {
    (void)device;
    memset(out, 0, sizeof *out);
    out->apiVersion = VK_API_VERSION_1_3;
    out->deviceType = VK_PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU;
    strcpy(out->deviceName, "Synthetic GPU");
}

static VKAPI_ATTR void VKAPI_CALL destroy_instance(VkInstance instance, const VkAllocationCallbacks *allocator) {
    (void)instance;
    (void)allocator;
    if (mode("crash-destroy")) crash();
}

__declspec(dllexport) VKAPI_ATTR PFN_vkVoidFunction VKAPI_CALL vkGetInstanceProcAddr(VkInstance instance,
                                                                                 const char *name) {
    (void)instance;
    SetErrorMode(SEM_FAILCRITICALERRORS | SEM_NOGPFAULTERRORBOX);
    if (!strcmp(name, "vkCreateInstance"))
        return mode("missing-create") ? NULL : (PFN_vkVoidFunction)create_instance;
    if (!strcmp(name, "vkEnumeratePhysicalDevices"))
        return mode("missing-enumerate") ? NULL : (PFN_vkVoidFunction)enumerate_devices;
    if (!strcmp(name, "vkGetPhysicalDeviceProperties"))
        return mode("missing-properties") ? NULL : (PFN_vkVoidFunction)properties;
    if (!strcmp(name, "vkDestroyInstance"))
        return mode("missing-destroy") ? NULL : (PFN_vkVoidFunction)destroy_instance;
    return NULL;
}
