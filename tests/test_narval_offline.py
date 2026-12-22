import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'workflow'))
import check_offline_startup as probe


class NarvalOfflineTests(unittest.TestCase):
    def test_narval_site_forces_offline_and_keeps_local_cache_bindings(self):
        env=dict(os.environ,WIGITS_WORKFLOW_DIR=str(ROOT/'workflow'),WIGITS_PROJECT_ROOT='/project/test/mohcc',WIGITS_RUN_ROOT='/scratch/test/analysis',NXF_OFFLINE='false')
        reply=subprocess.run(['bash','-c','source "$WIGITS_WORKFLOW_DIR/conf/narval_paths.env"; printf "%s\\n" "$NXF_OFFLINE" "$NXF_PLUGINS_DIR" "$WIGITS_SITE_CONFIG"'],env=env,text=True,capture_output=True,check=True)
        self.assertEqual(reply.stdout.splitlines(),['true','/project/test/mohcc/resources/nextflow/plugins',str(ROOT/'workflow/conf/narval.config')])

    def test_probe_uses_pinned_cache_and_no_analysis_input(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);plugin=root/'resources/nextflow/plugins/nf-schema-2.7.2'
            for name in ('classes/META-INF/MANIFEST.MF','classes/META-INF/extensions.idx','classes/META-INF/spec.json','lib/jmail-1.6.3.jar','lib/json-20240303.jar','lib/json-schema-1.5.0.jar'):
                p=plugin/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b'cached')
            (root/'resources/containers').mkdir(parents=True)
            image=root/'resources/containers/test.img';image.write_bytes(b'1234')
            config=root/'config.json';config.write_text(json.dumps(dict(project_root=str(root),native_source='/native',reference_root='/references',account='test',apptainer_module='apptainer/test')))
            original=json.loads
            def loads(text):return {'test.img':4} if 'quay.io-biocontainers' in text else original(text)
            calls=[]
            def invoke(argv,**kwargs):calls.append((argv,kwargs));return subprocess.CompletedProcess(argv,0,stdout='oncoanalyser Usage\n',stderr='')
            with patch.object(probe.json,'loads',side_effect=loads):result=probe.check(config,root/'test',invoke)
            self.assertEqual(result['status'],'PASS');self.assertFalse(result['analysis_submitted'])
            argv,kwargs=calls[-1];self.assertIn('--help',argv);self.assertNotIn('--input',argv)
            self.assertEqual(kwargs['env']['NXF_OFFLINE'],'true');self.assertEqual(kwargs['env']['NXF_PLUGINS_DIR'],str(plugin.parent))
            image.write_bytes(b'x')
            with patch.object(probe.json,'loads',side_effect=loads):
                with self.assertRaisesRegex(ValueError,'size differs'):probe.check(config,root/'test',invoke)

    def test_narval_profile_includes_validated_java17_without_fir_exclusions(self):
        text=(ROOT/'workflow/conf/narval.config').read_text()
        self.assertIn("includeConfig 'esvee_java17_recovery.config'",text)
        self.assertNotIn('fir_alignment_recovery',text)
        self.assertNotIn('fc30622',text)
        recovery=(ROOT/'workflow/conf/esvee_java17_recovery.config').read_text()
        self.assertIn("System.getenv('WIGITS_WORKFLOW_DIR')",recovery)

    def test_narval_probe_checks_actual_shim_binding_before_native_help(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);plugin=root/'resources/nextflow/plugins/nf-schema-2.7.2'
            for name in ('classes/META-INF/MANIFEST.MF','classes/META-INF/extensions.idx','classes/META-INF/spec.json','lib/jmail-1.6.3.jar','lib/json-20240303.jar','lib/json-schema-1.5.0.jar'):
                p=plugin/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b'cached')
            image=root/'resources/containers/quay.io-biocontainers-hmftools-esvee-2.0.1--hdfd78af_0.img'
            image.parent.mkdir(parents=True);image.write_bytes(b'1234')
            java=root/'jdk17';(java/'bin').mkdir(parents=True);(java/'bin/java').touch()
            config=root/'config.json';config.write_text(json.dumps(dict(site='narval',project_root=str(root),native_source='/native',reference_root='/references',account='test',apptainer_module='apptainer/test')))
            original=json.loads
            def loads(text):return {image.name:4} if 'quay.io-biocontainers' in text else original(text)
            calls=[]
            def invoke(argv,**kwargs):
                calls.append((argv,kwargs))
                return subprocess.CompletedProcess(argv,0,stdout='Esvee version 2.0.1' if 'esvee' in argv else 'oncoanalyser Usage',stderr='')
            with patch.object(probe.json,'loads',side_effect=loads),patch.object(probe,'NARVAL_JAVA17',java):
                result=probe.check(config,root/'test',invoke)
                self.assertEqual(result['status'],'PASS')
                command=calls[-2][0]
                self.assertIn('/cvmfs/soft.computecanada.ca:/cvmfs/soft.computecanada.ca:ro',command)
                self.assertIn(str(java)+':/opt/wigits-jdk17:ro',command)
                self.assertIn(str(ROOT/'workflow/esvee_java17.sh')+':/usr/local/bin/java:ro',command)
                self.assertIn('--help',calls[-1][0])
                self.assertEqual(calls[-1][1]['env']['WIGITS_WORKFLOW_DIR'],str(ROOT/'workflow'))
            (java/'bin/java').unlink()
            with patch.object(probe.json,'loads',side_effect=loads),patch.object(probe,'NARVAL_JAVA17',java):
                with self.assertRaisesRegex(ValueError,'Java17 runtime missing'):
                    probe.check(config,root/'missing',invoke)

if __name__=='__main__':unittest.main()
