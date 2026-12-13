import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('resources', ROOT/'workflow/build_input_resources.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class NarvalRnaWalltime(unittest.TestCase):
    def test_observed_failed_and_completed_inputs_have_conservative_limits(self):
        for size, initial, retry in [(867686337427, 24, 36),
                                     (2109551723309, 28, 42),
                                     (int(3152 * 1024**3), 42, 64)]:
            self.assertEqual(m.narval_rna_sort_time(size)['time_hours'], initial)
            self.assertEqual(m.narval_rna_sort_time(size, 2)['time_hours'], retry)

    def test_limits_increase_with_input_without_silently_clamping(self):
        self.assertEqual(m.narval_rna_sort_time(1024)['time_hours'], 24)
        with self.assertRaises(ValueError): m.narval_rna_sort_time(10**15)
        for size, attempt in [(0, 1), (-1, 1), (1024, 0), (1024, 3)]:
            with self.assertRaises(ValueError): m.narval_rna_sort_time(size, attempt)

    def test_generic_resources_are_unchanged(self):
        r = m.rna_allocation('SAMTOOLS_SORT', 867686337427)
        self.assertEqual((r['cpus'], r['memory_gb'], r['time_hours']), (64,112,10))
        self.assertEqual((ROOT/'workflow/conf/rna_sort_resources.config').read_text(),
                         m.render_rna_config(['SAMTOOLS_SORT']))

    def test_overlay_changes_only_sort_time_and_is_last_for_both_routes(self):
        config=(ROOT/'workflow/conf/narval_rna_sort_walltime.config').read_text()
        for directive in ['memory =', 'cpus =', 'ext.args', 'errorStrategy', 'maxRetries', 'beforeScript']:
            self.assertNotIn(directive, config)
        for name in ['narval_final.config', 'narval_runtime_recovery.config']:
            text=(ROOT/'workflow/conf'/name).read_text()
            self.assertTrue(text.rstrip().endswith("includeConfig 'narval_rna_sort_walltime.config'"))


if __name__ == '__main__': unittest.main()
