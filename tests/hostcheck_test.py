"""Exercise the real probe with a synthetic Windows Vulkan loader, without touching system drivers.

HOSTCHECK_TEST_CC selects clang; HOSTCHECK_TEST_INCLUDE optionally supplies Vulkan headers.
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from installer import steps


class ProbeResultTest(unittest.TestCase):
    def check(self, result=None, error=None):
        logs = []
        with tempfile.TemporaryDirectory() as tmp:
            layout = SimpleNamespace(clang=Path('clang'), deps=None, sysroot=None, dev=False)
            ctx = SimpleNamespace(layout=layout, temp=Path(tmp), reporter=SimpleNamespace(log=logs.append))
            responses = [SimpleNamespace(returncode=0, stdout='', stderr=''), error or result]
            with patch.object(steps, 'linux_glibc', return_value=None), \
                 patch.object(steps, 'linux_kernel', return_value=None), \
                 patch.object(steps.subprocess, 'run', side_effect=responses):
                try:
                    steps.Check().host(ctx)
                except steps.InstallError as exc:
                    return exc, logs
            self.fail('A failed probe must not permit installation')

    def test_crash_after_complete_json_is_rejected(self):
        host = dict(x86_64_v2=True, x86_64_v3=True, loader=True,
                    devices=[dict(name='synthetic', api=[1, 3, 0])])
        error, logs = self.check(SimpleNamespace(returncode=0xc0000005, stdout=json.dumps(host),
                                                stderr='hostcheck: vkDestroyInstance\n'))
        self.assertEqual(error.id, 'check.host_probe_failed')
        self.assertIn('vkDestroyInstance', '\n'.join(logs))
        self.assertIn('3221225477', str(error.params['code']))

    def test_crash_stage_is_preserved_without_json(self):
        error, logs = self.check(SimpleNamespace(returncode=0xc0000005, stdout='',
                                                stderr='hostcheck: vkCreateInstance\n'))
        self.assertEqual(error.id, 'check.host_probe_failed')
        self.assertIn('vkCreateInstance', '\n'.join(logs))

    def test_launch_policy_error_is_reported_without_traceback(self):
        blocked = OSError('Synthetic application control block (WinError 4551)')
        error, logs = self.check(error=blocked)
        self.assertEqual(error.id, 'check.host_probe_start_failed')
        self.assertIn('4551', str(error.params['detail']))
        self.assertIn('4551', '\n'.join(logs))


@unittest.skipUnless(os.name == 'nt', 'the synthetic loader is a Windows DLL')
class NativeProbeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        compiler = os.environ.get('HOSTCHECK_TEST_CC') or shutil.which('clang')
        if not compiler:
            raise unittest.SkipTest('clang is required for the native probe fixture')
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.folder = Path(cls.temp.name)
        cls.exe = cls.folder / 'hostcheck.exe'
        include = os.environ.get('HOSTCHECK_TEST_INCLUDE')
        cls.compiler, cls.include = compiler, include
        flags = ['-I', include] if include else []
        for source, out, extra in ((ROOT / 'installer/hostcheck.c', cls.exe, []),
                                   (ROOT / 'tests/hostcheck_loader_fixture.c', cls.folder / 'vulkan-1.dll', ['-shared'])):
            result = subprocess.run([compiler, '-O1', '-Wall', '-Wextra', '-Werror', *flags, *extra,
                                     str(source), '-o', str(out)], capture_output=True, text=True)
            if result.returncode:
                raise AssertionError(result.stdout + result.stderr)

    def run_probe(self, mode):
        return subprocess.run([str(self.exe)], cwd=self.folder, env=dict(os.environ, HOSTCHECK_FIXTURE=mode),
                              capture_output=True, text=True, timeout=20)

    def test_missing_dispatch_functions_fail_without_access_violation(self):
        for mode, function in (('missing-create', 'vkCreateInstance'),
                               ('missing-enumerate', 'vkEnumeratePhysicalDevices'),
                               ('missing-properties', 'vkGetPhysicalDeviceProperties'),
                               ('missing-destroy', 'vkDestroyInstance')):
            with self.subTest(mode=mode):
                result = self.run_probe(mode)
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn(function, result.stderr)

    def test_driver_faults_leave_a_stage(self):
        for mode, stage in (('crash-create', 'vkCreateInstance'), ('crash-enumerate', 'vkEnumeratePhysicalDevices'),
                            ('crash-destroy', 'vkDestroyInstance')):
            with self.subTest(mode=mode):
                result = self.run_probe(mode)
                self.assertEqual(result.returncode & 0xffffffff, 0xc0000005)
                self.assertTrue(result.stderr.rstrip().endswith(stage), result.stderr)

    def test_healthy_loader_is_accepted(self):
        result = self.run_probe('healthy')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)['devices'][0]['name'], 'Synthetic GPU')

    def test_enumeration_error_is_preserved(self):
        result = self.run_probe('enumerate-error')
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn('VkResult -3', result.stderr)

    def test_real_installer_rejects_cleanup_crash(self):
        logs = []
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp) / 'check'
            work.mkdir()
            shutil.copy2(self.folder / 'vulkan-1.dll', work / 'vulkan-1.dll')
            deps = Path(self.include).parent if self.include else None
            ctx = SimpleNamespace(layout=SimpleNamespace(clang=Path(self.compiler), deps=deps,
                                                        sysroot=None, dev=False),
                                  temp=Path(tmp), reporter=SimpleNamespace(log=logs.append))
            with patch.dict(os.environ, HOSTCHECK_FIXTURE='crash-destroy'), \
                 patch.object(steps, 'linux_glibc', return_value=None), \
                 patch.object(steps, 'linux_kernel', return_value=None):
                with self.assertRaises(steps.InstallError) as caught:
                    steps.Check().host(ctx)
            self.assertEqual(caught.exception.id, 'check.host_probe_failed')
            self.assertIn('0xC0000005', str(caught.exception.params['code']))
            self.assertIn('hostcheck: vkDestroyInstance', '\n'.join(logs))


if __name__ == '__main__':
    unittest.main()
