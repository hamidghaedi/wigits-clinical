"""Exercise destination checks before any BAM task and probe cleanup scope."""
from pathlib import Path
import tempfile
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'workflow'))
import fir_data_management as dm


class Client(dm.Globus):
    def __init__(self):
        super().__init__();self.file_mode='0664';self.directory_mode='2775'
        self.user='cacadmin';self.group='hghaedi';self.copies=[];self.removed=[];self.fail_probe=False;self.probe_size=0
    def call(self,*args):
        command,remote=args
        if command=='ls':
            name='SAMPLE' if remote.endswith('/RUN') else 'sample.bam'
            return dict(DATA=[dict(name=name,type='dir' if name=='SAMPLE' else 'file',user=self.user,group=self.group,
                                  permissions=self.directory_mode if name=='SAMPLE' else self.file_mode,link_target=None)])
        if command=='stat':return dict(type='file',size=self.probe_size)
        if command=='rm':self.removed.append(remote);return {}
        raise AssertionError(args)
    def transfer(self,receipt,source,destination,items,**kwargs):
        self.copies+=items;dm.save(receipt,dict(task_id='probe'));return 'probe'
    def wait(self,task,receipt):
        if self.fail_probe:raise ValueError('endpoint denied empty probe')
        dm.save(receipt,dict(status='SUCCEEDED'))


class PreflightTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.records=Path(t.name)/'receipts';self.target='/NAS/RUN/SAMPLE/sample.bam';self.client=Client()
    def check(self):return self.client.access_preflight('FIR','RC2',[self.target],self.records)
    def test_group_write_uses_only_empty_probe_and_removes_only_that_probe(self):
        result=self.check();self.assertEqual(result['status'],'READY')
        self.assertEqual(len(self.client.copies),1)
        source,target=self.client.copies[0];self.assertEqual(Path(source).stat().st_size,0)
        self.assertNotEqual(target,self.target);self.assertIn('/.mohccn-return-write-probe-',target)
        self.assertEqual(self.client.removed,['RC2:'+target])
    def test_readonly_existing_bam_fails_before_even_empty_probe(self):
        self.client.file_mode='0644'
        with self.assertRaisesRegex(ValueError,'before BAM'):self.check()
        self.assertEqual(self.client.copies,[]);self.assertEqual(self.client.removed,[])
    def test_readonly_directory_fails_before_probe(self):
        self.client.directory_mode='0755'
        with self.assertRaisesRegex(ValueError,'directory'):self.check()
        self.assertFalse(self.client.copies)
    def test_unknown_group_or_mode_is_not_assumed_writable(self):
        self.client.group='other'
        with self.assertRaises(ValueError):self.check()
        self.client.group='hghaedi';self.client.file_mode='rw-rw-r--'
        with self.assertRaisesRegex(ValueError,'Unrecognized'):self.check()
    def test_actual_return_owner_is_used_instead_of_group_bits(self):
        self.client.user='hghaedi';self.client.group='other';self.client.file_mode='0600';self.client.directory_mode='0700'
        self.check();self.assertEqual(len(self.client.copies),1)
    def test_endpoint_denial_does_not_delete_remote_objects(self):
        self.client.fail_probe=True
        with self.assertRaisesRegex(ValueError,'endpoint denied'):self.check()
        self.assertEqual(self.client.removed,[])
    def test_probe_changed_to_nonempty_file_is_retained(self):
        self.client.probe_size=1
        with self.assertRaisesRegex(ValueError,'identity changed'):self.check()
        self.assertEqual(self.client.removed,[])


if __name__=='__main__':unittest.main()
