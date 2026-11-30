"""The Windows Play entry point and its low-memory preset; no persistent environment or user settings changes."""
import json
import os
from pathlib import Path
import shutil
import subprocess

RESIDENT_MIB = 3328
POLICY = 'launch-settings.json'
HELPER = 'totk_memory_launcher.exe'
# Memory-pool sizes only: nothing here changes what the game looks like or its frame rate. Resolution, render scale,
# frame rate limit and texture format stay at the game's defaults (1920x1080 output, the game's own 1600x900 scene,
# 60 FPS) and stay the player's choice in the in-game menu and totk.ini; an environment variable would override those
# and grey them out in the menu. Where the GPU decodes ASTC in software the runtime picks the texture format itself
# (vk_astc.c, create_bc_pipeline): BC3 on GPUs with under 5 GiB of video memory or sharing system memory, RGBA8 on
# larger discrete GPUs, as upstream ships it.
# TOTK_TEX_DEDICATED_KIB: textures of 512 KiB and up get memory of their own and give it back when they go, instead of
# keeping half-empty 16 MiB pool blocks alive (sky island: -175 MiB process commit after the scene's textures drained,
# Depths -80 to -100 MiB, the surface camp about the same; same images, same frame times within run-to-run spread).
# TOTK_TEX_COMPACT: the smaller textures still in the pool move out of its emptiest blocks between submissions (an exact
# GPU copy each; 385 copies compared byte for byte in three scenes): the pool went from 19 to 10-15 blocks on the sky
# island and from 14 to 9 in the Depths, about 100 MiB less commit on top, frame times unchanged.
LOW_MEMORY = {
    'TOTK_TEX_BLOCK_MIB': '16', 'TOTK_TEX_DEDICATED_KIB': '512', 'TOTK_TEX_COMPACT': '1', 'TOTK_VMA_BLOCK_MIB': '16',
    'TOTK_UPLOAD_BLOCK_MIB': '4', 'TOTK_TEX_RELEASED_MIB': '1', 'TOTK_VRAM_HEADROOM': '0',
    'TOTK_SHADOW': '0', 'TOTK_XLATE_PROCS': '1', 'TOTK_PREWARM_XLATE': '1',
}


def command_and_environment(dest):
    dest = Path(dest)
    exe = dest / ('totk.exe' if os.name == 'nt' else 'totk')
    env = os.environ.copy()
    policy = dest / POLICY
    if os.name != 'nt' or not policy.is_file():
        return [str(exe)], env
    try:
        config = json.loads(policy.read_text(encoding='utf-8'))
    except (ValueError, UnicodeError) as error:
        raise OSError('Invalid game launch settings. Run setup again to restore the Play entry point.') from error
    if config != {'format': 1, 'low_memory': True, 'resident_mib': RESIDENT_MIB}:
        raise OSError('Unsupported game launch settings. Run setup again to restore the Play entry point.')
    helper = dest / HELPER
    if not helper.is_file():
        raise FileNotFoundError('The memory-budget launcher is missing. Run setup again to restore it.')
    env.update(LOW_MEMORY)
    return [str(helper), '--resident-mib', str(RESIDENT_MIB), '--', str(exe)], env


def install(dest, layout):
    """Install a relocatable Windows Play command. Existing totk.ini and profiles are untouched."""
    if os.name != 'nt':
        return
    dest = Path(dest)
    helper = layout.root / 'bin' / HELPER
    if not helper.is_file():
        if not getattr(layout, 'dev', False):
            raise FileNotFoundError('Setup is missing its memory-budget launcher. Extract the complete setup package.')
        # Developer layouts have a compiler and source, but no release bin directory.
        source = layout.root / 'installer' / 'memory_launcher.c'
        result = subprocess.run([str(layout.clang), '-O2', '-march=x86-64', str(source),
                                 '-lshell32', '-o', str(dest / HELPER)],
                                capture_output=True, text=True)
        if result.returncode:
            raise OSError('Could not build the memory-budget launcher: ' + result.stderr.strip())
    else:
        shutil.copy2(helper, dest / HELPER)
    config = {'format': 1, 'low_memory': True, 'resident_mib': RESIDENT_MIB}
    (dest / POLICY).write_text(json.dumps(config, indent=2) + '\n', encoding='utf-8')
    lines = ['@echo off', 'setlocal']
    lines += [f'set "{key}={value}"' for key, value in LOW_MEMORY.items()]
    # pushd preserves the caller's directory and handles relocated folders containing spaces.
    lines += ['pushd "%~dp0"',
              f'"%~dp0{HELPER}" --resident-mib {RESIDENT_MIB} -- "%~dp0totk.exe" %*',
              'set "game_exit=%errorlevel%"', 'popd', 'exit /b %game_exit%']
    (dest / 'Play.cmd').write_text('\r\n'.join(lines) + '\r\n', encoding='ascii', newline='')
