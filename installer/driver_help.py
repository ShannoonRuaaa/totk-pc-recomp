"""Official graphics-driver pages; opened only after the player clicks a vendor."""

DRIVER_URLS = {
    'NVIDIA': 'https://www.nvidia.com/en-us/drivers/',
    'AMD': 'https://www.amd.com/en/support/download/drivers.html',
    'Intel': 'https://www.intel.com/content/www/us/en/download-center/home.html',
}

GPU_ERRORS = {'check.vulkan_missing', 'check.vulkan_no_device', 'check.vulkan_too_old', 'check.gpu_extensions'}


def needed(error):
    return bool(error and error[0] in GPU_ERRORS)


def game_path(dest):
    import os
    from pathlib import Path
    return Path(dest) / ('totk.exe' if os.name == 'nt' else 'totk')
