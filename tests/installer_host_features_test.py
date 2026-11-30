"""Preflight must find one GPU meeting all requirements before extraction or compilation."""
import copy
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from installer import steps


class HostFeaturesTest(unittest.TestCase):
    gpu = dict(name='fixture GPU', api=[1, 3, 0], extension_query_ok=True,
               missing_extensions=[], feature_query_ok=True, missing_features=[])

    def check(self, devices):
        host = dict(x86_64_v2=True, x86_64_v3=True, loader=True, devices=devices)
        with tempfile.TemporaryDirectory() as tmp:
            layout = SimpleNamespace(clang=Path('clang'), deps=None, sysroot=None, dev=False)
            ctx = SimpleNamespace(layout=layout, temp=Path(tmp), reporter=SimpleNamespace(log=lambda _: None))
            with patch.object(steps.subprocess, 'run', side_effect=[
                SimpleNamespace(returncode=0, stdout='', stderr=''),
                SimpleNamespace(returncode=0, stdout=json.dumps(host), stderr='')]):
                steps.Check().host(ctx)
            return ctx

    def test_one_complete_device_is_sufficient(self):
        bad = copy.deepcopy(self.gpu)
        bad['missing_features'] = ['geometryShader']
        self.assertEqual(self.check([bad, self.gpu]).cpu, 'v3')

    def test_missing_or_unqueried_features_fail_preflight(self):
        for change in ({'missing_features': ['shaderInt64']}, {'feature_query_ok': False},
                       {'feature_query_ok': None}, {'extension_query_ok': False}):
            with self.subTest(change=change):
                gpu = dict(self.gpu, **change)
                with self.assertRaisesRegex(steps.InstallError, 'check.gpu_extensions'):
                    self.check([gpu])

    def test_requirements_cannot_be_combined_across_devices(self):
        old = dict(self.gpu, api=[1, 2, 0])
        missing = dict(self.gpu, missing_features=['depthClipControl'])
        with self.assertRaisesRegex(steps.InstallError, 'check.gpu_extensions'):
            self.check([old, missing])


if __name__ == '__main__':
    unittest.main()
