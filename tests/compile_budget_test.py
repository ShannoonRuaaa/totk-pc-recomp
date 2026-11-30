"""Installer compiler concurrency must account for memory left after the OS and other processes."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from build_game import compile_budget, GiB, JOB_MEM


class CompileBudgetTest(unittest.TestCase):
    def test_four_gb_pc_with_two_gb_free_uses_two_or_fewer_jobs(self):
        budget = compile_budget(4 * GiB, 2 * GiB)
        self.assertLessEqual(budget, int(2 * GiB * 0.8))
        self.assertLessEqual(max(1, budget // JOB_MEM), 2)

    def test_job_headroom_limits_a_large_host(self):
        self.assertLessEqual(compile_budget(64 * GiB, GiB), int(GiB * 0.8))

    def test_unknown_available_memory_preserves_total_cap(self):
        self.assertEqual(compile_budget(4 * GiB, None), int(4 * GiB * 0.8))
        self.assertEqual(compile_budget(128 * GiB, None), 50 * GiB)

    def test_zero_headroom_does_not_wrap_to_a_large_budget(self):
        self.assertEqual(compile_budget(4 * GiB, 0), 0)


if __name__ == '__main__':
    unittest.main()
