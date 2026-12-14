import gzip
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('recovery', Path(__file__).resolve().parents[1]/'workflow/prepare_full_fastqs.py')
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)


class Source:
    def __init__(self, *args, **kwargs): self.stdout = io.BytesIO()
    def __enter__(self): return self
    def __exit__(self, *args): return False
    def wait(self): return 0
    def terminate(self): pass


class BasicRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name); self.bam = root/'source.bam'; self.bam.write_bytes(b'fixture')
        self.args = SimpleNamespace(bam=self.bam, sample='fixture', outdir=root/'output', threads=8)
        self.commands = []; self.orphan = False; self.fail = False

    def run_tool(self, command, **kwargs):
        self.commands.append(command)
        if command[1] == 'view': kwargs['stdout'].write('@HD\tSO:coordinate\n')
        if command[1] == 'fastq':
            if self.fail: raise subprocess.CalledProcessError(1, command)
            for flag in ('-1', '-2'):
                Path(command[command.index(flag)+1]).write_bytes(gzip.compress(b'@read\nACGT\n+\nHHHH\n'))
            for flag in ('-s', '-0'):
                Path(command[command.index(flag)+1]).write_bytes(b'orphan' if self.orphan and flag == '-s' else b'')

    def invoke(self):
        with patch.object(tool.subprocess, 'run', side_effect=self.run_tool), patch.object(tool.subprocess, 'Popen', Source), patch.object(tool, 'validate_fastqs', side_effect=AssertionError('No full reread')):
            tool.recover_basic(self.args)

    def test_basic_recovery_never_rescans_and_preserves_source(self):
        before = self.bam.read_bytes(); self.invoke()
        self.assertEqual(self.bam.read_bytes(), before)
        self.assertFalse(any('flagstat' in c for c in self.commands))
        command = next(c for c in self.commands if c[1] == 'fastq')
        self.assertEqual(command[command.index('-F')+1], '0x900')
        self.assertIn('-O', command)
        self.assertIsNone(json.loads((self.args.outdir/'completion.json').read_text())['read_pairs'])

    def test_unpaired_reads_are_retained_and_hold_paired_only_release(self):
        self.orphan = True
        with self.assertRaisesRegex(ValueError, 'Unpaired/other'): self.invoke()
        self.assertTrue((self.args.outdir/'fixture.singletons.fastq').is_file())
        self.assertFalse((self.args.outdir/'completion.json').exists())

    def test_conversion_failure_does_not_publish_completion(self):
        self.fail = True
        with self.assertRaises(subprocess.CalledProcessError): self.invoke()
        self.assertFalse((self.args.outdir/'completion.json').exists())

    def test_existing_output_is_not_replaced(self):
        self.args.outdir.mkdir()
        with self.assertRaises(FileExistsError): self.invoke()


if __name__ == '__main__': unittest.main()
