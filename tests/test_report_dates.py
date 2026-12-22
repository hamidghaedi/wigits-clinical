import importlib.util
from pathlib import Path
import unittest
import tempfile

SPEC = importlib.util.spec_from_file_location('report_dates', Path(__file__).parents[1] / 'workflow/report_dates.py')
dates = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(dates)


class ReportDatesTests(unittest.TestCase):
    def test_laboratory_and_generated_dates_use_the_same_display_format(self):
        original = dict(run_date='12/14/2026', report_date='2026-12-19', batch_id='BATCH_2026-12-14')
        result = dates.report_metadata(original)
        self.assertEqual(result, dict(run_date='2026-12-14', report_date='2026-12-19', batch_id='BATCH_2026-12-14'))
        self.assertEqual(original['run_date'], '12/14/2026')

    def test_month_first_leap_day_and_iso_timestamp(self):
        for raw, expected in [('3/2/2026', '2026-03-02'), ('2/29/2024', '2024-02-29'),
                              ('2026/12/14', '2026-12-14'), ('2026-12-14T23:30:00-05:00', '2026-12-14')]:
            with self.subTest(raw=raw):
                self.assertEqual(dates.report_date(raw), expected)

    def test_missing_or_invalid_dates_are_not_invented(self):
        for raw, expected in [(None, ''), ('', ''), ('UNKNOWN', 'UNKNOWN'),
                              ('Not available', 'Not available'), ('2/30/2026', '2/30/2026')]:
            with self.subTest(raw=raw):
                self.assertEqual(dates.report_date(raw), expected)

    def test_repeated_source_date_formats_collapse_without_losing_other_dates(self):
        self.assertEqual(dates.report_date('12/14/2026; 2026-12-14; 12/15/2026'), '2026-12-14; 2026-12-15')

    def test_report_only_manifest_binds_all_retained_metrics_and_preserves_original_dates(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            names = ['LIB_S1_L001.fastp' + suffix for suffix in ('.json', '.html', '.version.txt')]
            names += ['LIB' + suffix for suffix in ('.insert_size_metrics.txt', '.insert_size_histogram.pdf',
                      '.picard.version.txt', '.wgs_metrics.txt', '.bammetrics.version.txt', '.coverage.bed')]
            for name in names:
                (root / name).write_text('retained metric')
            manifest = dict(samples=[dict(sample_id='LIB', fastqs=[dict(label='S1_L001')])],
                            run_metadata={'RUN': dict(run_date='12/14/2026', report_date='2026-12-19')})
            result = dates.refresh_manifest(manifest, root)
            self.assertEqual(result['source_run_metadata'], manifest['run_metadata'])
            self.assertEqual(result['run_metadata']['RUN']['run_date'], '2026-12-14')
            self.assertEqual(set(result['samples'][0]['reuse']), {'fastp', 'insert', 'coverage'})
            self.assertNotIn('reuse', manifest['samples'][0])
            (root / names[0]).unlink()
            with self.assertRaisesRegex(ValueError, 'retained QC metric'):
                dates.refresh_manifest(manifest, root)


if __name__ == '__main__':
    unittest.main()
