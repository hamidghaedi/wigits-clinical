import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'workflow'))
import neo_interface as ni
import neo_candidates
import neo_export
import neo_hla_support


class HlaFieldWidth(unittest.TestCase):
    def test_preserves_canonical_fields(self):
        for value in ('B*07:370', 'C*07:298', 'A*123:01', 'DPB1*104:01'):
            self.assertEqual(ni.normalise_allele(value), 'HLA-' + value)
            self.assertEqual(ni.normalise_allele('HLA-' + value, prefix=False), value)

    def test_compact_names_use_case_identity(self):
        self.assertEqual(ni.normalise_allele('B07370', known_alleles=['B*07:370']), 'HLA-B*07:370')
        self.assertEqual(ni.normalise_allele('C07298', known_alleles=['C*07:298']), 'HLA-C*07:298')
        self.assertEqual(ni.normalise_allele('A12301', known_alleles=['A*123:01']), 'HLA-A*123:01')
        for values in ([], ['B*07:02'], ['B*07:370', 'B*073:70']):
            with self.assertRaises(ValueError):
                ni.normalise_allele('B07370', known_alleles=values)

    def test_export_and_native_peptide_join_preserve_rare_allele(self):
        fixture = ROOT / 'tests/fixtures/neo_interface/subject_a'
        with tempfile.TemporaryDirectory() as tmp:
            case = Path(tmp) / 'subject_a'
            shutil.copytree(fixture, case)
            files = list((case / 'lilac').glob('*.lilac.tsv'))
            self.assertEqual(len(files), 1)
            original = files[0].read_text()
            self.assertIn('C*07:02', original)
            files[0].write_text(original.replace('C*07:02', 'C*07:298'))
            peptide = next((case / 'neo/scorer').glob('*.neo.peptide_scores.tsv'))
            peptide.write_text(peptide.read_text().replace('C0702', 'C07298'))
            _, manifest = neo_export.Exporter(str(case), str(Path(tmp) / 'export'), case='TEST').run()
            self.assertIn('HLA-C*07:298', manifest['hla']['alleles'])
            builder = neo_candidates.CandidateBuilder(str(case), str(Path(tmp)), str(Path(tmp) / 'review'), 'TEST')
            peptides, _ = builder.neo_peptides()
            self.assertTrue(any(allele == 'HLA-C*07:298' for _, allele in peptides))

    def test_predictor_support_is_explicit_without_substitution(self):
        class Pan:
            def valid_allele_names(self): return ['HLA-B*07:370', 'HLA-A*02:01']
        class Restricted:
            def valid_allele_names(self): return ['HLA-A*02:01']
        classes = dict(MHCflurry=Pan, MHCflurryEL=Pan, MHCnuggetsI=Restricted)
        result = neo_hla_support.support(['HLA-B*07:370'], classes)
        self.assertEqual(result['status'], 'LIMITED')
        self.assertFalse(result['allele_support']['HLA-B*07:370']['MHCnuggetsI'])
        self.assertFalse(result['allele_substitution'])
        blocked = neo_hla_support.support(['HLA-C*07:298'], classes)
        self.assertEqual(blocked['status'], 'BLOCKED')
        self.assertEqual(blocked['unsupported_by_all'], ['HLA-C*07:298'])


if __name__ == '__main__':
    unittest.main()
