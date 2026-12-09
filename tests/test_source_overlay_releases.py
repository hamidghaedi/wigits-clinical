"""Exercise the release builder through real Git checkouts and fail-closed anchors."""
import importlib.util
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('source_builder',ROOT/'workflow/prepare_oncoanalyser_source_values.py')
builder=importlib.util.module_from_spec(spec);spec.loader.exec_module(builder)

class SourceOverlayReleaseTests(unittest.TestCase):
    def test_pinned_release_builds_preserve_analytical_source(self):
        for release,orange in [('3.0.0','5.0.1'),('3.0.1','5.0.3')]:
            with self.subTest(release=release),tempfile.TemporaryDirectory() as tmp:
                base=Path(tmp)/'base';base.mkdir();dest=Path(tmp)/'overlay'
                def git(*args):
                    return subprocess.check_output(['git','-C',str(base),*args],text=True).strip()
                git('init','--quiet');git('config','user.name','Synthetic test');git('config','user.email','test@example.invalid')
                module=base/'modules/local/orange/main.nf';module.parent.mkdir(parents=True)
                module.write_text("    def log_level_arg = 'unchanged'\n    orange \\n        ${args}\n    path 'versions.yml'\n        orange: native\n    END_VERSIONS\n")
                outputs=base/'subworkflows/local/prepare_outputs/main.nf';outputs.parent.mkdir(parents=True)
                anchor='            channel.topic(\'orange_json\').map { meta, d ->                      return ["${meta.key}/orange/${d.name}", d] },'
                outputs.write_text(anchor+'\n'+anchor+'\n')
                (base/'nextflow.config').write_text("version         = '"+release+"'\n")
                (base/'analytical.nf').write_text('unchanged native caller\n')
                git('add','.');git('commit','--quiet','-m','fixture');sha=git('rev-parse','HEAD')
                old=module.read_bytes()
                with patch.dict(builder.RELEASES,{release:(sha,release+'-test',orange)}),patch.object(sys,'argv',['builder',str(base),str(dest),'--upstream-version',release]):
                    builder.main()
                text=(dest/'modules/local/orange/main.nf').read_text()
                self.assertIn('hmftools-orange-'+orange+'-0/orange.jar',text)
                self.assertIn('CorrectedOrangeApplication',text)
                self.assertEqual((dest/'analytical.nf').read_bytes(),(base/'analytical.nf').read_bytes())
                self.assertEqual(module.read_bytes(),old)
                self.assertEqual(git('status','--porcelain'),'')
                self.assertEqual(subprocess.check_output(['git','-C',str(dest),'status','--porcelain'],text=True),'')

    def test_ambiguous_or_missing_upstream_anchor_is_rejected(self):
        for text in ['', 'anchor anchor']:
            with self.assertRaisesRegex(ValueError,'Pinned upstream source differs'):
                builder.replace_once(text,'anchor','replacement')

if __name__=='__main__':unittest.main()
