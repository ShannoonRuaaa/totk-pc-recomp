"""Compile the actual binding parser/editor and check replacement of existing keys.

Run on the test machine with --cc <clang> --out build/<new-directory>.
--source <checkout> selects unchanged source for the before comparison.
Only configuration access and logging are stubbed; no SDL or game data is used.
"""
import argparse
from pathlib import Path
import subprocess
import sys


DRIVER = r'''
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "input_map.h"
const char *cfg_get(const char *name) { (void)name; return NULL; }
double cfg_double(const char *name) { (void)name; return 8; }
void rt_log(const char *fmt, ...) { (void)fmt; }
static unsigned failures;
static void check(int ok, const char *what) {
    printf("%s %s\n", ok ? "PASS" : "FAIL", what);
    failures += !ok;
}
static int keys_are(const InputMap *m, int action, const uint8_t *want, int n) {
    uint8_t got[INPUT_BINDING_MAX];
    return input_map_keys_of(m, action, got, INPUT_BINDING_MAX) == n && !memcmp(got, want, (size_t)n);
}
int main(void) {
    input_map_reset();
    InputMap m = input_map;
    check(input_map_set_key(&m, B_Y, 0, KEY_MOUSE_L) == -1 &&
              keys_are(&m, B_Y, (uint8_t[]){KEY_MOUSE_L, KEY_T}, 2),
          "recapture primary preserves alternate");
    m = input_map;
    check(input_map_set_key(&m, B_Y, 1, KEY_T) == -1 &&
              keys_are(&m, B_Y, (uint8_t[]){KEY_MOUSE_L, KEY_T}, 2),
          "recapture alternate preserves primary");
    m = input_map;
    input_map_set_key(&m, B_Y, 1, KEY_MOUSE_L);
    check(keys_are(&m, B_Y, (uint8_t[]){KEY_MOUSE_L}, 1),
          "alternate replaced by primary removes old alternate");
    m = input_map;
    input_map_set_key(&m, B_Y, 0, KEY_T);
    check(keys_are(&m, B_Y, (uint8_t[]){KEY_T}, 1),
          "primary replaced by alternate keeps one copy");
    input_map_bind("Y", "key:f2,key:f3,key:f4,pad:default");
    m = input_map;
    input_map_set_key(&m, B_Y, 1, KEY_F2);
    check(keys_are(&m, B_Y, (uint8_t[]){KEY_F2, KEY_F4}, 2),
          "replace original slot before removing earlier duplicate");
    m = input_map;
    input_map_set_key(&m, B_Y, 0, KEY_F2);
    check(keys_are(&m, B_Y, (uint8_t[]){KEY_F2, KEY_F3, KEY_F4}, 3),
          "recapture first of three preserves both other keys");
    input_map_reset();
    m = input_map;
    check(input_map_set_key(&m, B_A, 0, KEY_F) == B_ZR &&
              keys_are(&m, B_A, (uint8_t[]){KEY_F}, 1) &&
              keys_are(&m, B_ZR, (uint8_t[]){KEY_X}, 1),
          "taking a key from another action preserves its alternate");
    m = input_map;
    input_map_set_key(&m, B_Y, 1, KEY_NONE);
    check(keys_are(&m, B_Y, (uint8_t[]){KEY_MOUSE_L}, 1), "clear alternate");
    m = input_map;
    input_map_set_key(&m, B_A, 1, KEY_F2);
    check(keys_are(&m, B_A, (uint8_t[]){KEY_E, KEY_F2}, 2), "append an alternate");
    uint8_t pads[INPUT_PAD_BINDING_MAX];
    for (int layout = 0; layout < PAD_LAYOUT_COUNT; layout++) {
        int n = input_map_pads_of(&input_map, B_A, layout, pads, INPUT_PAD_BINDING_MAX);
        uint8_t got[INPUT_PAD_BINDING_MAX];
        check(input_map_pads_of(&m, B_A, layout, got, INPUT_PAD_BINDING_MAX) == n && !memcmp(pads, got, (size_t)n),
              "editing keys preserves gamepad layout");
    }
    printf("Binding recapture: %u failures\n", failures);
    return failures ? 1 : 0;
}
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cc', required=True)
    parser.add_argument('--out', required=True, type=Path)
    parser.add_argument('--source', type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    root, out = args.source.resolve(), args.out.resolve()
    if not any(out.is_relative_to(root / name) for name in ('build', 'generated')):
        parser.error('--out must be below the source checkout build/ or generated/')
    if out.exists():
        parser.error('--out must name a new directory')
    out.mkdir(parents=True)
    driver = out / 'input_binding_recapture.c'
    driver.write_text(DRIVER, encoding='utf-8')
    executable = out / 'input_binding_recapture.exe'
    result = subprocess.run([args.cc, '-std=c11', '-Wall', '-Wextra', '-I', str(root / 'runtime'),
                             str(root / 'runtime/input_map.c'), str(driver), '-lm', '-o', str(executable)])
    return result.returncode if result.returncode else subprocess.run([str(executable)]).returncode


if __name__ == '__main__':
    sys.exit(main())
